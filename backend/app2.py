
import os
from contextlib import asynccontextmanager
from typing import TypedDict, Annotated
import json
from langchain_core.messages import SystemMessage
from io import BytesIO
from pypdf import PdfReader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
import json
from langgraph.types import Command, interrupt

from dotenv import load_dotenv
load_dotenv()
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
import requests

import psycopg
from fastapi import FastAPI, Path, HTTPException, Query, UploadFile, File, Form, HTTPException
from supabase import create_client, Client
from starlette.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, StrictBool
from langgraph.prebuilt import InjectedState

from langchain_groq import ChatGroq
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_mcp_adapters.client import MultiServerMCPClient

from langgraph.graph import StateGraph, START
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from uuid import uuid4, UUID


embeddings = GoogleGenerativeAIEmbeddings(
    model="gemini-embedding-001"
)

splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200
)


# ---------------------------------------------------------
# Environment variables
# ---------------------------------------------------------

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing from .env")

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
SUPABASE_STORAGE_BUCKET = os.getenv("SUPABASE_STORAGE_BUCKET")

if not all([
    SUPABASE_URL,
    SUPABASE_SERVICE_ROLE_KEY,
    SUPABASE_STORAGE_BUCKET
]):
    raise ValueError("Supabase Storage configuration is missing")

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB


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


from langchain_core.tools import tool
from langgraph.types import interrupt


@tool
def purchase_stock(
    stock_symbol: str,
    quantity: int,
    price: float
):
    """
    Purchase a stock after obtaining human approval.

    Args:
        stock_symbol: Stock ticker symbol, e.g. NVDA, AAPL.
        quantity: Number of shares to purchase.
        price: Proposed price per share.
    """

    # Validate inputs
    if quantity <= 0:
        return {
            "status": "error",
            "message": "Quantity must be greater than zero."
        }

    if price <= 0:
        return {
            "status": "error",
            "message": "Price must be greater than zero."
        }

    stock_symbol = stock_symbol.upper().strip()

    total_amount = quantity * price

    # Pause execution and send purchase details to frontend
    approved = interrupt({
        "action": "purchase_stock",
        "stock_symbol": stock_symbol,
        "quantity": quantity,
        "price_per_share": price,
        "total_amount": total_amount,
        "message": (
            f"Do you approve purchasing {quantity} "
            f"shares of {stock_symbol}?"
        )
    })

    # User rejected
    if approved is not True:
        return {
            "status": "rejected",
            "stock_symbol": stock_symbol,
            "quantity": quantity,
            "message": "Purchase rejected by the user."
        }

    # Dummy execution after approval
    transaction_id = f"DEMO-{stock_symbol}-{quantity}"

    return {
        "status": "success",
        "transaction_id": transaction_id,
        "stock_symbol": stock_symbol,
        "quantity": quantity,
        "price_per_share": price,
        "total_amount": total_amount,
        "message": (
            f"Successfully purchased {quantity} "
            f"shares of {stock_symbol} (DEMO)."
        )
    }




@tool
async def rag_tool(
    query: str,
    thread_id: Annotated[str, InjectedState("thread_id")]
) -> str:
    """
    Search PDFs uploaded in the current conversation.
    Use this tool when the user asks questions about their uploaded documents.
    """

    try:
        # 1. Generate embedding for the user's query
        query_vector = await embeddings.aembed_query(query)

        if len(query_vector) != 3072:
            raise ValueError(
                f"Expected 3072 dimensions, got {len(query_vector)}"
            )

        vector_string = "[" + ",".join(
            str(value) for value in query_vector
        ) + "]"

        # 2. Search only completed documents in this conversation
        async with await psycopg.AsyncConnection.connect(
            DATABASE_URL
        ) as conn:

            async with conn.cursor() as cur:

                await cur.execute(
                    """
                    SELECT
                        dc.content,
                        d.filename,
                        dc.page_number,
                        dc.embedding <=> %s::extensions.vector AS distance
                    FROM document_chunks dc
                    JOIN documents d
                        ON dc.document_id = d.id
                    WHERE
                        d.thread_id = %s
                        AND d.status = 'completed'
                        AND dc.embedding IS NOT NULL
                    ORDER BY
                        dc.embedding <=> %s::extensions.vector
                    LIMIT 4;
                    """,
                    (
                        vector_string,
                        thread_id,
                        vector_string
                    )
                )

                results = await cur.fetchall()

        # 3. Handle empty retrieval
        if not results:
            return (
                "No relevant document content was found in the PDFs "
                "uploaded to this conversation."
            )

        # 4. Format retrieved chunks
        context = []

        for content, filename, page_number, distance in results:

            context.append(
                f"""
                Source: {filename}
                Page: {page_number}
                Content:
                {content}
                """
            )

        return "\n\n---\n\n".join(context)

    except Exception as e:
        print("RAG retrieval error:", str(e))
        return f"Document retrieval failed: {str(e)}"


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
    thread_id: str


# ---------------------------------------------------------
# Global objects initialized during FastAPI startup
# ---------------------------------------------------------

model = None
llm_with_tools = None
workflow = None
mcp_client = None
supabase: Client = None


# ---------------------------------------------------------
# LLM node
# ---------------------------------------------------------


async def chat_node(state: Convo):

    system_prompt = SystemMessage(
        content="""
        You are a helpful AI assistant with access to external tools.

        Tool usage instructions:

        1. If the user asks questions about PDFs or documents
           uploaded in the current conversation, use rag_tool.

        2. Use the retrieved document content to answer accurately.

        3. Do not invent information that is not present in
           the retrieved document content.

        4. When possible, mention the filename and page number
           of the information used.

        5. If no relevant document content is found, tell the
           user that you could not find the answer in their
           uploaded documents.

        6. Use MCP tools when the user's request requires
           external information or another available capability.

        7. For ordinary questions, answer normally without
           unnecessarily calling tools.
        """
    )

    response = await llm_with_tools.ainvoke(
        [system_prompt] + state["messages"]
    )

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
    global supabase

    # Initialize Supabase Storage client
    supabase = create_client(
        SUPABASE_URL,
        SUPABASE_SERVICE_ROLE_KEY
    )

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
    mcp_tools = mcp_tool + [get_stock_price,rag_tool,purchase_stock]  # Add the stock price tool to the list, also the RAG tool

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


async def ingest_document(
    document_id: str,
    file_bytes: bytes
):

    # ---------------------------------
    # 1. Extract text from PDF
    # ---------------------------------

    pdf_reader = PdfReader(BytesIO(file_bytes))

    documents = []

    for page_number, page in enumerate(pdf_reader.pages, start=1):

        page_text = page.extract_text()

        if page_text and page_text.strip():

            documents.append(
                Document(
                    page_content=page_text,
                    metadata={
                        "document_id": document_id,
                        "page_number": page_number
                    }
                )
            )

    if not documents:
        raise ValueError("No extractable text found in PDF")

    # ---------------------------------
    # 2. Split documents into chunks
    # ---------------------------------

    chunks = splitter.split_documents(documents)

    if not chunks:
        raise ValueError("No text chunks generated from PDF")

    print(f"Generated {len(chunks)} chunks")

    # ---------------------------------
    # 3. Generate embeddings
    # ---------------------------------

    texts = [
        chunk.page_content
        for chunk in chunks
    ]

    vectors = await embeddings.aembed_documents(texts)

    if len(vectors) != len(chunks):
        raise ValueError("Embedding count does not match chunk count")

    # Validate embedding dimensions against pgvector column
    for vector in vectors:
        if len(vector) != 3072:
            raise ValueError(
                f"Expected 3072-dimensional embeddings, got {len(vector)}"
            )

    print(f"Generated {len(vectors)} embeddings")

    # ---------------------------------
    # 4. Store chunks and embeddings
    # ---------------------------------

    async with await psycopg.AsyncConnection.connect(
        DATABASE_URL
    ) as conn:

        async with conn.cursor() as cur:

            # Remove previous chunks if this document is being retried
            await cur.execute(
                """
                DELETE FROM document_chunks
                WHERE document_id = %s
                """,
                (document_id,)
            )

            for index, (chunk, vector) in enumerate(
                zip(chunks, vectors)
            ):

                # Convert Python list into pgvector format
                vector_string = "[" + ",".join(
                    str(value) for value in vector
                ) + "]"

                metadata = json.dumps(chunk.metadata)

                await cur.execute(
                    """
                    INSERT INTO document_chunks (
                        document_id,
                        content,
                        chunk_index,
                        page_number,
                        embedding,
                        metadata
                    )
                    VALUES (
                        %s,
                        %s,
                        %s,
                        %s,
                        %s::extensions.vector,
                        %s::jsonb
                    )
                    """,
                    (
                        document_id,
                        chunk.page_content,
                        index,
                        chunk.metadata.get("page_number"),
                        vector_string,
                        metadata
                    )
                )

            # ---------------------------------
            # 5. Mark document as completed
            # ---------------------------------

            await cur.execute(
                """
                UPDATE documents
                SET status = 'completed'
                WHERE id = %s
                """,
                (document_id,)
            )

    print(f"Document {document_id} processed successfully")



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

class ApprovalRequest(BaseModel):
    thread_id: str
    approved: StrictBool

async def handle_workflow_result(result, thread_id):

    # Check whether LangGraph paused for human approval
    interrupts = result.get("__interrupt__", [])

    if interrupts:

        approval_requests = [
            item.value for item in interrupts
        ]

        return JSONResponse(
            content={
                "status": "awaiting_approval",
                "thread_id": thread_id,
                "approval_requests": approval_requests
            }
        )

    # Workflow completed normally
    assistant_message = normalize_message_content(
        result["messages"][-1].content
    )

    # Save the assistant's response
    await save_message(
        thread_id,
        "assistant",
        assistant_message
    )

    return JSONResponse(
        content={
            "status": "completed",
            "thread_id": thread_id,
            "assistant_message": assistant_message
        }
    )


# ---------------------------------------------------------
# Existing chat endpoint
# ---------------------------------------------------------


@app.post("/old_chat")
async def old_chat(request: OldChatRequest):

    message = request.message
    thread_id = request.thread_id

    # Save user's message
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

    # Execute workflow
    result = await workflow.ainvoke(
        {
            "messages": [
                HumanMessage(content=message)
            ],
            "thread_id": thread_id
        },
        config=config,
    )

    # Handle normal response or HITL interrupt
    return await handle_workflow_result(
        result,
        thread_id
    )



# ---------------------------------------------------------
# New chat endpoint
# ---------------------------------------------------------


@app.post("/new_chat")
async def new_chat(request: NewChatRequest):

    message = request.message

    # Generate title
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
            HumanMessage(content=create_summary_prompt)
        ]
    )

    title = normalize_message_content(
        title_result.content
    ).strip().strip('"')

    if not title:
        title = message[:20]

    # Create thread
    thread_id = await create_thread(title)

    # Save user message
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

    # Execute workflow
    result = await workflow.ainvoke(
        {
            "messages": [
                HumanMessage(content=message)
            ],
            "thread_id": thread_id
        },
        config=config,
    )

    # Handle normal response or HITL interrupt
    return await handle_workflow_result(
        result,
        thread_id
    )



@app.post("/documents/upload")
async def upload_document(
    thread_id: str = Form(...),
    file: UploadFile = File(...)
):

    # ---------------------------------
    # 1. Validate thread ID
    # ---------------------------------

    try:
        thread_uuid = UUID(thread_id)
        thread_id = str(thread_uuid)

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid thread ID"
        )

    # ---------------------------------
    # 2. Validate filename and extension
    # ---------------------------------

    filename = (
        (file.filename or "")
        .replace("\\", "/")
        .split("/")[-1]
    )

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed"
        )

    # ---------------------------------
    # 3. Read and validate file
    # ---------------------------------

    file_bytes = await file.read(MAX_FILE_SIZE + 1)

    if not file_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty"
        )

    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File size exceeds 20 MB limit"
        )

    if not file_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400,
            detail="Invalid PDF file"
        )

    # ---------------------------------
    # 4. Verify thread exists
    # ---------------------------------

    async with await psycopg.AsyncConnection.connect(
        DATABASE_URL
    ) as conn:

        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT thread_id
                FROM threads
                WHERE thread_id = %s
                """,
                (thread_id,)
            )

            thread = await cur.fetchone()

    if not thread:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    # ---------------------------------
    # 5. Generate document ID and path
    # ---------------------------------

    document_id = str(uuid4())

    storage_path = f"{thread_id}/{document_id}.pdf"

    file_size = len(file_bytes)

    # ---------------------------------
    # 6. Upload PDF to Supabase Storage
    # ---------------------------------

    try:

        await run_in_threadpool(
            lambda: supabase.storage
                .from_(SUPABASE_STORAGE_BUCKET)
                .upload(
                    path=storage_path,
                    file=file_bytes,
                    file_options={
                        "content-type": "application/pdf",
                        "upsert": "false"
                    }
                )
        )

    except Exception as e:

        print("Storage upload error:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Failed to upload PDF to Supabase Storage"
        )

    # ---------------------------------
    # 7. Insert document metadata
    # ---------------------------------

    try:

        async with await psycopg.AsyncConnection.connect(
            DATABASE_URL
        ) as conn:

            async with conn.cursor() as cur:

                await cur.execute(
                    """
                    INSERT INTO documents (
                        id,
                        thread_id,
                        filename,
                        storage_path,
                        file_size,
                        status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        document_id,
                        thread_id,
                        filename,
                        storage_path,
                        file_size,
                        "processing"
                    )
                )

    except Exception as e:

        print("Database insertion error:", str(e))

        # Roll back Storage upload
        try:
            await run_in_threadpool(
                lambda: supabase.storage
                    .from_(SUPABASE_STORAGE_BUCKET)
                    .remove([storage_path])
            )

        except Exception as cleanup_error:
            print("Storage cleanup error:", str(cleanup_error))

        raise HTTPException(
            status_code=500,
            detail="Failed to save document metadata"
        )

    # ---------------------------------
    # 8. Extract, chunk, embed and store
    # ---------------------------------

    try:

        await ingest_document(
            document_id=document_id,
            file_bytes=file_bytes
        )

    except Exception as e:

        print("Document ingestion error:", str(e))

        # Mark document as failed
        try:

            async with await psycopg.AsyncConnection.connect(
                DATABASE_URL
            ) as conn:

                async with conn.cursor() as cur:
                    await cur.execute(
                        """
                        UPDATE documents
                        SET status = 'failed'
                        WHERE id = %s
                        """,
                        (document_id,)
                    )

        except Exception as status_error:
            print("Status update error:", str(status_error))

        raise HTTPException(
            status_code=500,
            detail="PDF uploaded, but document processing failed"
        )

    # ---------------------------------
    # 9. Return response
    # ---------------------------------

    return {
        "message": "PDF uploaded and processed successfully",
        "document_id": document_id,
        "thread_id": thread_id,
        "filename": filename,
        "storage_path": storage_path,
        "file_size": file_size,
        "status": "completed"
    }


@app.post("/approved")
async def approved(request: ApprovalRequest):

    thread_id = request.thread_id

    config = {
        "configurable": {
            "thread_id": thread_id,
        },
        "recursion_limit": 25,
    }

    # Resume the previously interrupted workflow
    result = await workflow.ainvoke(
        Command(
            resume=request.approved
        ),
        config=config,
    )

    # Handle another interrupt or final response
    return await handle_workflow_result(
        result,
        thread_id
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
