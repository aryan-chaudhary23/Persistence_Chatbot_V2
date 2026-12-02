
import os
from contextlib import asynccontextmanager
from typing import TypedDict, Annotated
import json

from dotenv import load_dotenv
load_dotenv()
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
import requests

import psycopg
from fastapi import FastAPI, Path
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from langchain_groq import ChatGroq
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_mcp_adapters.client import MultiServerMCPClient

from langgraph.graph import StateGraph, START
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver


# ---------------------------------------------------------
# Environment variables
# ---------------------------------------------------------

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing from .env")


# ---------------------------------------------------------
# MCP server configuration
# ---------------------------------------------------------

MCP_SERVERS = {
    "deepwiki": {
        "transport": "http",
        "url": "https://mcp.deepwiki.com/mcp",
    },
    "context7": {
        "transport": "http",
        "url": "https://mcp.context7.com/mcp",
    },
    "purili": {
        "transport": "streamable_http",
        "url": "https://puri.li/mcp"
    }
}

@tool
def get_stock_price(symbol: str) -> dict:
    """
    Fetch the current stock price for a given symbol (e.g. 'AAPL', 'TSLA').
    using Alpha Vantage with API key from environment variable ALPHA_VANTAGE_API_KEY.
    """
    try:
        url = f"https://www.alphavantage.co/query?function=GLOBAL_QUOTE&symbol={symbol}&apikey={os.getenv('ALPHA_VANTAGE_API_KEY')}"
        r= requests.get(url)
        return r.json()
    except Exception as e:
        return {"error": str(e)}
# Optional servers are enabled only when their API key exists.
# This avoids trying to connect to protected servers without credentials.

exa_api_key = os.getenv("EXA_API_KEY")
if exa_api_key:
    MCP_SERVERS["exa"] = {
        "transport": "http",
        "url": "https://mcp.exa.ai/mcp",
        "headers": {
            "Authorization": f"Bearer {exa_api_key}",
        },
    }

hf_token = os.getenv("HF_TOKEN")
if hf_token:
    MCP_SERVERS["huggingface"] = {
        "transport": "http",
        "url": "https://huggingface.co/mcp",
        "headers": {
            "Authorization": f"Bearer {hf_token}",
        },
    }

github_token = os.getenv("GITHUB_TOKEN")
if github_token:
    MCP_SERVERS["github"] = {
        "transport": "http",
        "url": "https://api.githubcopilot.com/mcp/",
        "headers": {
            "Authorization": f"Bearer {github_token}",
        },
    }


# ---------------------------------------------------------
# LangGraph state
# ---------------------------------------------------------

class Convo(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


# ---------------------------------------------------------
# Global objects initialized during FastAPI startup
# ---------------------------------------------------------

model = None
llm_with_tools = None
workflow = None
mcp_client = None


# ---------------------------------------------------------
# LLM node
# ---------------------------------------------------------

async def chat_node(state: Convo):
    """
    The model receives the conversation messages.
    It can either answer the user or request an MCP tool.
    """

    response = await llm_with_tools.ainvoke(state["messages"])

    return {
        "messages": [response]
    }


# ---------------------------------------------------------
# FastAPI lifespan
# Initialize MCP tools and PostgreSQL checkpointer
# ---------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global model
    global llm_with_tools
    global workflow
    global mcp_client

    # 1. Create the Groq model
    model = ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite",
        timeout=60,       # Request timeout in seconds
        max_retries=2,    # Retry transient failures
    )

    # 2. Connect to MCP servers and retrieve their tools
    mcp_client = MultiServerMCPClient(
        MCP_SERVERS,
        tool_name_prefix=True,
    )

    mcp_tool = await mcp_client.get_tools()
    mcp_tools = mcp_tool + [get_stock_price]  # Add the stock price tool to the list

    print("\nMCP tools loaded:")
    for mcp_tool in mcp_tools:
        print(f"- {mcp_tool.name}")

    if not mcp_tools:
        raise RuntimeError("No MCP tools were loaded.")

    # 3. Bind the MCP tools to the model
    llm_with_tools = model.bind_tools(mcp_tools)

    # 4. Build the LangGraph workflow
    graph = StateGraph(Convo)

    graph.add_node("chat_node", chat_node)
    graph.add_node("tools", ToolNode(mcp_tools))

    graph.add_edge(START, "chat_node")

    graph.add_conditional_edges(
        "chat_node",
        tools_condition,
    )

    graph.add_edge("tools", "chat_node")

    # 5. Initialize asynchronous PostgreSQL checkpointing
    async with AsyncPostgresSaver.from_conn_string(
        DATABASE_URL
    ) as checkpointer:

        await checkpointer.setup()

        workflow = graph.compile(
            checkpointer=checkpointer
        )

        print("\nChatbot backend started successfully.")

        yield

    print("Chatbot backend shut down.")


# ---------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------
# PostgreSQL helper functions
# These use async psycopg connections
# ---------------------------------------------------------

async def create_thread(title="New Chat"):
    async with await psycopg.AsyncConnection.connect(
        DATABASE_URL
    ) as conn:

        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO threads (title)
                VALUES (%s)
                RETURNING thread_id;
                """,
                (title,),
            )

            row = await cur.fetchone()
            thread_id = row[0]

    return str(thread_id)


def normalize_message_content(content):
    """
    Convert LangChain message content into text
    that can be stored in PostgreSQL.
    """

    # Normal text response
    if isinstance(content, str):
        return content

    # LangChain may return content as a list of blocks
    if isinstance(content, list):
        text_parts = []

        for item in content:
            if isinstance(item, str):
                text_parts.append(item)

            elif isinstance(item, dict):
                text = item.get("text")

                if isinstance(text, str):
                    text_parts.append(text)

        if text_parts:
            return "\n".join(text_parts)

    # If content is a dictionary, try extracting its text
    if isinstance(content, dict):
        text = content.get("text")

        if isinstance(text, str):
            return text

    # Last resort: safely convert dict/list to JSON text
    if isinstance(content, (dict, list)):
        return json.dumps(content, ensure_ascii=False)

    return str(content)


async def save_message(thread_id, role, content):

    # Ensure PostgreSQL receives a string, not a dict/list
    content = normalize_message_content(content)

    async with await psycopg.AsyncConnection.connect(
        DATABASE_URL
    ) as conn:

        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO messages (thread_id, role, content)
                VALUES (%s, %s, %s);
                """,
                (thread_id, role, content),
            )

async def get_threads():
    async with await psycopg.AsyncConnection.connect(
        DATABASE_URL
    ) as conn:

        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT *
                FROM threads
                ORDER BY updated_at DESC;
                """
            )

            rows = await cur.fetchall()

            threads = []

            for row in rows:
                threads.append({
                    "thread_id": str(row[0]),
                    "title": row[1],
                    "created_at": (
                        row[2].isoformat() if row[2] else None
                    ),
                    "updated_at": (
                        row[3].isoformat() if row[3] else None
                    ),
                })

            return threads


async def delete_thread(thread_id):
    async with await psycopg.AsyncConnection.connect(
        DATABASE_URL
    ) as conn:

        async with conn.cursor() as cur:
            await cur.execute(
                """
                DELETE FROM threads
                WHERE thread_id = %s;
                """,
                (thread_id,),
            )


async def get_messages(thread_id):
    async with await psycopg.AsyncConnection.connect(
        DATABASE_URL
    ) as conn:

        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, thread_id, role, content, created_at
                FROM messages
                WHERE thread_id = %s
                ORDER BY created_at ASC;
                """,
                (thread_id,),
            )

            rows = await cur.fetchall()

            messages = []

            for row in rows:
                messages.append({
                    "id": row[0],
                    "thread_id": str(row[1]),
                    "role": row[2],
                    "content": row[3],
                    "created_at": (
                        row[4].isoformat() if row[4] else None
                    ),
                })

            return messages


# ---------------------------------------------------------
# API endpoints
# ---------------------------------------------------------

@app.get("/threads")
async def read_threads():
    return await get_threads()


@app.get("/threads/{thread_id}/messages")
async def read_messages(
    thread_id: str = Path(
        ...,
        description="The ID of the thread to retrieve messages from",
    )
):
    return await get_messages(thread_id)


@app.delete("/threads/{thread_id}")
async def delete_thread_endpoint(
    thread_id: str = Path(
        ...,
        description="The ID of the thread to delete",
    )
):
    await delete_thread(thread_id)

    return JSONResponse(
        content={
            "status": "Thread deleted successfully"
        }
    )


# ---------------------------------------------------------
# Request models
# ---------------------------------------------------------

class OldChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    thread_id: str = Field(..., min_length=1)


class NewChatRequest(BaseModel):
    message: str = Field(..., min_length=1)


# ---------------------------------------------------------
# Existing chat endpoint
# ---------------------------------------------------------

@app.post("/old_chat")
async def old_chat(request: OldChatRequest):

    message = request.message
    thread_id = request.thread_id

    # Save the user's message in the messages table
    await save_message(
        thread_id,
        "user",
        message,
    )

    config = {
        "configurable": {
            "thread_id": thread_id,
        },
        "recursion_limit": 25,
    }

    # Run the LangGraph workflow asynchronously
    result = await workflow.ainvoke(
        {
            "messages": [
                HumanMessage(content=message)
            ]
        },
        config=config,
    )

    assistant_message = normalize_message_content(result["messages"][-1].content)

    # Save the assistant's reply
    await save_message(
        thread_id,
        "assistant",
        assistant_message,
    )

    return JSONResponse(
        content={
            "assistant_message": assistant_message
        }
    )


# ---------------------------------------------------------
# New chat endpoint
# ---------------------------------------------------------

@app.post("/new_chat")
async def new_chat(request: NewChatRequest):

    message = request.message

    # Generate a title for the new conversation
    create_summary_prompt = f"""
    Generate a short, meaningful title for a new chat conversation.

    User message:
    {message}

    Rules:
    - Maximum 5 words.
    - Return only the title.
    - Do not include quotation marks.
    - Do not include explanations.
    """

    title_result = await model.ainvoke(
        [
            HumanMessage(
                content=create_summary_prompt
            )
        ]
    )

    title = normalize_message_content(title_result.content).strip().strip('"')

    # Fallback if the model returns an empty title
    if not title:
        title = message[:20]

    # Create the thread in PostgreSQL
    thread_id = await create_thread(title)

    # Save the first user message
    await save_message(
        thread_id,
        "user",
        message,
    )

    config = {
        "configurable": {
            "thread_id": thread_id,
        },
        "recursion_limit": 25,
    }

    # Run the LangGraph workflow asynchronously
    result = await workflow.ainvoke(
        {
            "messages": [
                HumanMessage(content=message)
            ]
        },
        config=config,
    )

    assistant_message = normalize_message_content(result["messages"][-1].content)

    # Save the assistant's reply
    await save_message(
        thread_id,
        "assistant",
        assistant_message,
    )

    return JSONResponse(
        content={
            "assistant_message": assistant_message,
            "thread_id": thread_id,
        }
    )


# ---------------------------------------------------------
# Health check
# ---------------------------------------------------------

@app.get("/health")
async def health_check():
    return JSONResponse(
        content={
            "status": "healthy"
        }
    )
