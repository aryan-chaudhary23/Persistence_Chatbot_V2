<div align="center">

# 🤖 Persistence Chatbot — V2

### A persistent, tool-using AI assistant with document-aware RAG, MCP integration, and Human-in-the-Loop control.

<p>
  <img src="https://img.shields.io/badge/Version-2.0-7C3AED?style=for-the-badge" alt="Version 2.0">
  <img src="https://img.shields.io/badge/Python-3.x-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/LangGraph-Agent%20Orchestration-1C3C3C?style=for-the-badge" alt="LangGraph">
  <img src="https://img.shields.io/badge/React-Frontend-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React">
  <img src="https://img.shields.io/badge/PostgreSQL-Persistence-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Supabase-Document%20Storage-3FCF8E?style=for-the-badge&logo=supabase&logoColor=white" alt="Supabase">
  <img src="https://img.shields.io/badge/Hugging%20Face-LLM-FFD21E?style=for-the-badge&logo=huggingface&logoColor=black" alt="Hugging Face">
</p>

**Persistence Chatbot** is more than a conventional chatbot. It is a full-stack, stateful AI assistant that can retain conversations, reason over uploaded PDF documents, use external tools through MCP, and pause for human approval before proceeding with sensitive actions.

</div>

---

## 📌 Table of Contents

- [What is Persistence Chatbot?](#-what-is-persistence-chatbot)
- [What's New in V2](#-whats-new-in-v2)
- [Feature Highlights](#-feature-highlights)
- [System Architecture](#️-system-architecture)
- [How It Works](#-how-it-works)
  - [Persistent Conversations](#1--persistent-conversations)
  - [Document Upload and RAG](#2--document-upload-and-rag)
  - [Tool Calling and MCP](#3--tool-calling-and-mcp)
  - [Human-in-the-Loop](#4--human-in-the-loop-hitl)
- [Technology Stack](#️-technology-stack)
- [Project Structure](#-project-structure)
- [Database and Persistence Design](#️-database-and-persistence-design)
- [API Overview](#-api-overview)
- [Environment Configuration](#-environment-configuration)
- [Run Locally](#️-run-locally)
- [Deployment](#-deployment)
- [Observability and Debugging](#-observability-and-debugging)
- [Security Notes](#-security-notes)
- [Engineering Decisions](#-engineering-decisions)
- [Roadmap](#-roadmap)
- [Learning Outcomes](#-learning-outcomes)
- [Author](#-author)

---

## 🧠 What is Persistence Chatbot?

Persistence Chatbot is a full-stack conversational AI application built with **React, FastAPI, LangGraph, PostgreSQL, and Hugging Face**.

The first version focused on solving a fundamental limitation of ordinary chatbot implementations: conversation state is often held only in application memory. When a backend process restarts, that state can disappear.

V2 takes the project further by turning the chatbot into a **stateful AI assistant with document retrieval, tool integration, and approval-aware workflows**.

The application brings together four important capabilities:

1. **Persistent conversations** — conversations are identified by thread IDs and their LangGraph workflow state is checkpointed in PostgreSQL.
2. **Document-aware answers** — users can upload PDFs and ask questions grounded in their document content using Retrieval-Augmented Generation (RAG).
3. **Tool-enabled assistance** — the LangGraph workflow can connect to tools, including tools exposed through the Model Context Protocol (MCP).
4. **Human-controlled actions** — workflows can pause at an approval boundary and wait for a user's decision before continuing.

The goal is to combine the convenience of a conversational interface with the reliability and extensibility of a structured AI workflow.

---

## 🚀 What's New in V2?

V2 introduces a major shift from a persistent chatbot to a **document-aware, tool-enabled, human-supervised AI assistant**.

| Capability | V1 | V2 |
|---|---:|---:|
| Stateful, thread-based conversations | ✅ | ✅ |
| PostgreSQL-backed LangGraph checkpoints | ✅ | ✅ |
| React chat interface and conversation history | ✅ | ✅ |
| PDF upload from the chat interface | — | ✅ |
| Document retrieval and RAG-based responses | — | ✅ |
| Supabase-backed PDF storage | — | ✅ |
| Tool-enabled LangGraph workflow | — | ✅ |
| MCP integration | — | ✅ |
| Human-in-the-Loop approval flow | — | ✅ |
| LangSmith tracing and workflow inspection | ✅ | ✅ |

### V2 at a glance

- 📄 **Upload a PDF** from an existing conversation and make its content available to the assistant.
- 🔎 **Ask questions about the uploaded document** instead of manually searching through pages.
- 🧠 **Retrieve relevant context** and use it to ground the model's answer.
- 🛠️ **Use tools when appropriate**, rather than relying only on the model's internal knowledge.
- 🔌 **Integrate MCP-compatible tools and servers** through the Model Context Protocol.
- ✋ **Pause for human approval** when a workflow reaches an action that requires confirmation.
- 💾 **Resume the same workflow** after the user responds, using the conversation's thread identity and persisted state.

---

## ✨ Feature Highlights

### 💬 1. Persistent, Thread-Based Conversations

Every conversation is associated with a unique `thread_id`. LangGraph uses this identifier to load and update the correct workflow state.

This enables the assistant to continue a conversation across separate API requests without treating every message as an isolated interaction.

**What this enables:**
- Multiple independent conversations.
- Retrieval of earlier conversation state.
- Continuation of an existing conversation.
- Conversation history displayed in the frontend.
- Persistence across backend restarts when the database remains available.

### 💾 2. PostgreSQL-Backed Workflow Persistence

The application uses LangGraph's PostgreSQL checkpointer rather than relying on an in-memory-only saver.

```text
User message
     │
     ▼
LangGraph workflow
     │
     ▼
PostgreSQL Checkpointer
     │
     ├── Save workflow state
     └── Restore state using thread_id
```

The checkpointer stores the state required by the LangGraph workflow. Separately, application-level `threads` and `messages` tables support the chat interface, conversation titles, and message history.

### 📄 3. PDF Upload and Document Management

V2 allows users to attach PDF documents to a conversation through the React interface.

**Document flow:**

1. The user starts or opens a conversation.
2. The user selects a PDF using the document-upload control.
3. The frontend sends the file to the FastAPI backend along with the conversation's `thread_id`.
4. The backend validates the conversation identifier and the uploaded file.
5. The PDF is stored using Supabase Storage.
6. The document can then be processed for retrieval so that relevant content can be used when answering questions.

The upload endpoint is designed to accept PDF files and validate the file type, conversation ID, and file size. The configured upload limit in the implementation is 20 MB.

> **UI note:** Document attachment is available from within an existing chat. Start a conversation first, then use the PDF upload option in that chat.

### 🔎 4. Retrieval-Augmented Generation (RAG)

The RAG pipeline gives the chatbot access to information from user-provided documents.

Instead of asking the language model to answer a document-specific question from its general knowledge, the application retrieves relevant document content and supplies it as context for response generation.

**Conceptual RAG pipeline:**

```text
                  PDF Upload
                      │
                      ▼
                FastAPI Backend
                      │
                      ▼
              Supabase Storage
                      │
                      ▼
              PDF Text Extraction
                      │
                      ▼
              Text Chunking
                      │
                      ▼
              Embedding Generation
                      │
                      ▼
             Vector Representation
                      │
                      ▼
              Document Retrieval
                      │
                      ▼
             Relevant Context
                      │
                      ▼
                LLM Response
```

**How document question-answering works:**

```text
User asks a question
        │
        ▼
RAG / retrieval step
        │
        ▼
Search document knowledge
        │
        ▼
Retrieve relevant chunks
        │
        ▼
Provide retrieved context to the LLM
        │
        ▼
Generate a context-aware answer
```

The document-processing approach uses PDF loading, text splitting, and embedding generation. Text is divided into manageable chunks with overlap so that context spanning chunk boundaries is less likely to be lost.

**Why RAG?**
- Answers can be grounded in the user's own document.
- Users can query lengthy PDFs conversationally.
- The model receives relevant passages instead of the entire document.
- The retrieval layer can be extended to support more document types and knowledge sources.

The intended assistant workflow can also use tools or web search when the answer is not available in the retrieved document context, rather than treating every question as a document-only question.

### 🛠️ 5. Tool Calling and Agentic Workflows

V2 extends the chatbot beyond a simple prompt-and-response loop.

The LangGraph workflow can coordinate model reasoning and tool execution. Depending on the user's request and the tools made available to the workflow, the assistant can decide when an external capability is needed.

This creates a more flexible pattern:

```text
User request
     │
     ▼
LLM / LangGraph
     │
     ▼
Does the task need a tool?
     │
  ┌──┴───┐
  │      │
 No     Yes
  │      │
  ▼      ▼
Answer  Select / invoke tool
             │
             ▼
        Tool result
             │
             ▼
        LLM processes result
             │
             ▼
           Answer
```

Tool integration makes the application extensible: new capabilities can be added to the workflow without rebuilding the chat interface around each individual tool.

### 🔌 6. Model Context Protocol (MCP) Integration

The application includes MCP integration to connect the chatbot workflow with tools exposed through the **Model Context Protocol**.

MCP provides a standard way for AI applications to discover and interact with external tool capabilities through MCP servers.

At a high level:

```text
              Persistence Chatbot
                      │
                      ▼
                LangGraph Agent
                      │
                      ▼
                 MCP Client
                      │
             MCP communication
                      │
          ┌───────────┼───────────┐
          ▼           ▼           ▼
       MCP Tool    MCP Tool    MCP Tool
       Server A    Server B    Server C
```

**Why MCP?**
- Separates tool implementations from the chatbot's core workflow.
- Provides a standard integration boundary for external capabilities.
- Makes it easier to extend the assistant with additional MCP-compatible servers.
- Supports a modular tool ecosystem rather than hard-coding every integration into the frontend.

The tools available at runtime depend on the MCP servers configured for the backend. The chatbot does not automatically have access to every MCP server or external service.

### ✋ 7. Human-in-the-Loop (HITL)

Not every action should be executed automatically by an AI system.

V2 introduces a **Human-in-the-Loop** flow that allows the LangGraph workflow to pause and request user input or approval before continuing with an action that requires human confirmation.

For example, imagine an assistant that can prepare a stock-purchase action. Rather than immediately executing the action, the workflow can pause and ask the user to approve or reject it. The example illustrates the approval pattern; actual actions depend on the tools configured in the application.

**HITL workflow:**

```text
User request
     │
     ▼
LangGraph Agent
     │
     ▼
Action requires approval?
     │
     ▼
Pause workflow
     │
     ▼
Return approval request to frontend
     │
     ▼
User reviews the request
     │
     ├───────────────┐
     ▼               ▼
  Approve          Reject / respond
     │               │
     └───────┬───────┘
             ▼
      Resume workflow
             │
             ▼
     Continue execution
             │
             ▼
       Final response
```

**Key characteristics:**
- The workflow can pause instead of blindly proceeding.
- The frontend can present the approval request to the user.
- The user's response is sent back to the backend.
- The workflow resumes using the same conversation/thread context.
- The assistant can continue based on the user's decision.

This pattern is useful for actions that may have external consequences, such as transactions, purchases, updates, or other operations where explicit confirmation is desirable.

### 📊 8. LangSmith Observability

LangSmith is integrated for tracing and inspecting LangChain/LangGraph executions.

It helps with:
- Inspecting model and workflow runs.
- Understanding the sequence of operations in a graph.
- Debugging tool and workflow behaviour.
- Reviewing execution traces associated with conversations.
- Investigating unexpected outputs and failures.

### 🎨 9. Modern React Chat Interface

The frontend is built with React and Tailwind CSS.

It provides the user-facing experience for:
- Starting and continuing conversations.
- Navigating conversation threads.
- Viewing chat messages.
- Sending prompts to the backend.
- Uploading PDF documents within a conversation.
- Interacting with approval requests in the HITL flow.

React Context is used to share application-level state across relevant frontend components.

---

## 🏗️ System Architecture

The application separates the frontend, API layer, orchestration layer, model, persistence layer, document storage, and external tool integrations.

```text
┌───────────────────────────────────────────────────────────────────┐
│                         REACT FRONTEND                            │
│                                                                   │
│   Chat UI  │  Thread Sidebar  │  Message View  │  PDF Upload      │
│                         Tailwind CSS                              │
│                    React Context / Store                          │
└──────────────────────────────┬────────────────────────────────────┘
                               │
                         HTTP / REST API
                               │
                               ▼
┌───────────────────────────────────────────────────────────────────┐
│                         FASTAPI BACKEND                           │
│                                                                   │
│  Chat Routes │ Upload Routes │ Thread Management │ HITL Handling  │
│                                                                   │
│               Request Validation / Application Logic              │
└──────────────────────────────┬────────────────────────────────────┘
                               │
                               ▼
┌───────────────────────────────────────────────────────────────────┐
│                            LANGGRAPH                              │
│                                                                   │
│        Stateful Agent Workflow / Conditional Routing              │
│                                                                   │
│       ┌───────────────┬────────────────┬────────────────┐          │
│       ▼               ▼                ▼                │          │
│    LLM Node        RAG Node         Tool Node           │          │
│       │               │                │                │          │
│       │               ▼                ▼                │          │
│       │        Document Search      MCP Client          │          │
│       │               │                │                │          │
│       │               ▼                ▼                │          │
│       │         Retrieved Data    MCP Tool Servers      │          │
│       │                                                │          │
│       └───────────────┬────────────────────────────────┘          │
│                       ▼                                           │
│               HITL Approval Gate                                  │
│                       │                                           │
│               Pause / Resume                                      │
└───────────────┬──────────────────────────────┬────────────────────┘
                │                              │
                ▼                              ▼
┌────────────────────────────┐  ┌───────────────────────────────────┐
│         POSTGRESQL         │  │             SUPABASE              │
│                            │  │                                   │
│  Application Data          │  │  PDF / Document Storage           │
│  • Threads                 │  │  Document assets                  │
│  • Messages                │  │  Storage paths / references        │
│                            │  │                                   │
│  LangGraph Checkpoints     │  └───────────────────────────────────┘
│  • Workflow state          │
│  • Conversation state      │
└────────────────────────────┘

             ┌───────────────────────────────┐
             │       HUGGING FACE            │
             │       LLM Inference           │
             └───────────────────────────────┘

             ┌───────────────────────────────┐
             │          LANGSMITH            │
             │       Tracing / Debugging     │
             └───────────────────────────────┘
```

> The diagram is a logical overview. Exact graph nodes, routing conditions, model providers, and configured MCP servers are determined by the backend implementation and environment.

---

## 🔄 How It Works

### 1. 💬 Persistent Conversations

```text
React UI
   │
   ▼
POST /new_chat or existing-chat request
   │
   ▼
FastAPI
   │
   ▼
Create / identify thread_id
   │
   ▼
LangGraph workflow
   │
   ▼
Load or create checkpoint
   │
   ▼
Generate assistant response
   │
   ▼
Save updated state
   │
   ▼
Return response to frontend
```

The `thread_id` is the key that connects a user's conversation to its saved LangGraph state. When a user sends another message in the same conversation, the backend can use that same identifier to continue the existing workflow.

### 2. 📄 Document Upload and RAG

The document flow connects the frontend upload experience to backend processing and retrieval.

```text
React upload control
        │
        ▼
PDF + thread_id
        │
        ▼
FastAPI upload endpoint
        │
        ├── Validate UUID / thread
        ├── Validate PDF file
        └── Enforce upload size limit
        │
        ▼
Supabase Storage
        │
        ▼
Document ingestion
        │
        ├── Extract PDF text
        ├── Split text into chunks
        └── Generate embeddings
        │
        ▼
Retrieval-ready document data
        │
        ▼
User asks a question
        │
        ▼
Retrieve relevant chunks
        │
        ▼
LLM generates grounded response
```

**Chunking and embeddings**

Long documents are split into smaller text segments before embedding. A chunking strategy with overlap helps retain continuity between neighbouring segments. Embeddings represent text as vectors so that semantically relevant passages can be retrieved for a question.

The document ingestion and retrieval layer can be evolved independently from the chat UI and conversation persistence layer.

### 3. 🛠️ Tool Calling and MCP

When a request requires an external capability, the agent can route execution to a configured tool. MCP provides a standard interface to tools hosted by MCP servers.

```text
Prompt → Agent → Tool selection → MCP tool call
                                  │
                                  ▼
                             Tool output
                                  │
                                  ▼
                         Agent interprets result
                                  │
                                  ▼
                              Response
```

### 4. ✋ Human-in-the-Loop (HITL)

The HITL flow introduces a pause/resume boundary into the workflow.

```text
Agent reaches approval step
          │
          ▼
Workflow pauses
          │
          ▼
Approval details returned to UI
          │
          ▼
User makes a decision
          │
          ▼
Decision submitted to backend
          │
          ▼
Graph resumes with same thread context
          │
          ▼
Workflow continues
```

Keeping the same thread identity is important: the approval response must resume the relevant workflow rather than accidentally starting an unrelated conversation.

---

## 🧰 Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React | Chat interface and user interaction |
| Styling | Tailwind CSS | Responsive UI styling |
| Frontend state | React Context | Shared application state |
| Backend | FastAPI | REST API, validation, orchestration entry points |
| Agent workflow | LangGraph | Stateful graph execution, routing, pause/resume |
| Language model | Hugging Face | LLM inference |
| Conversation database | PostgreSQL | Threads, messages, and persistent workflow state |
| Checkpointing | LangGraph PostgreSQL checkpointer | Persisting and restoring graph state |
| Document storage | Supabase Storage | Uploaded PDF storage |
| Retrieval | RAG pipeline | Document chunking, embeddings, and retrieval |
| Tool integration | MCP | Connecting to MCP-compatible tools and servers |
| Observability | LangSmith | Tracing and debugging |
| Deployment | Render | Backend hosting; frontend deployed separately |

---

## 📁 Project Structure

The exact filenames can vary as the application evolves. The repository is organized around separate frontend and backend applications.

```text
Persistence_Chatbot/
│
├── backend/
│   ├── app.py                  # FastAPI application and API routes
│   ├── requirements.txt        # Python dependencies
│   ├── .env                    # Local environment variables (not committed)
│   └── ...
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/         # Chat UI, sidebar, messages, controls
│   │   ├── context/            # Shared frontend state
│   │   ├── ...
│   │   └── App.js
│   ├── package.json
│   └── ...
│
├── .gitignore
└── README.md
```

---

## 🗄️ Database and Persistence Design

The project uses PostgreSQL for two related but distinct responsibilities:

1. **Application data** — conversation threads and individual messages.
2. **LangGraph checkpointing** — workflow state required to continue a graph execution.

### Application-level schema

```text
┌──────────────────────────────┐
│            threads           │
├──────────────────────────────┤
│ 🔑 thread_id   UUID          │
│    title       TEXT          │
│    created_at  TIMESTAMPTZ   │
│    updated_at  TIMESTAMPTZ   │
└───────────────┬──────────────┘
                │
                │ 1 ───────── N
                │
┌───────────────▼──────────────┐
│           messages           │
├──────────────────────────────┤
│ 🔑 id          BIGINT        │
│ 🔗 thread_id   UUID          │
│    role        TEXT          │
│    content     TEXT          │
│    created_at  TIMESTAMPTZ   │
└──────────────────────────────┘
```

### `threads`

| Column | Type | Purpose |
|---|---|---|
| `thread_id` | UUID | Unique conversation identifier |
| `title` | TEXT | Conversation title shown in the UI |
| `created_at` | TIMESTAMPTZ | Creation timestamp |
| `updated_at` | TIMESTAMPTZ | Last-update timestamp |

### `messages`

| Column | Type | Purpose |
|---|---|---|
| `id` | BIGINT | Unique message identifier |
| `thread_id` | UUID | Conversation to which the message belongs |
| `role` | TEXT | Message role, such as `user` or `assistant` |
| `content` | TEXT | Message content |
| `created_at` | TIMESTAMPTZ | Message timestamp |

### Application data vs. LangGraph checkpoints

```text
Application tables                 LangGraph persistence

threads                            Graph execution
   │                                     │
   ▼                                     ▼
messages                           PostgreSQL checkpointer
   │                                     │
   ▼                                     ▼
Chat list and history              Workflow state and resume
```

These layers complement one another. The application tables provide a straightforward model for the UI, while the LangGraph checkpointer persists graph execution state.

### Document storage

Uploaded PDFs are stored through Supabase Storage. The backend handles the upload and document processing flow, while the RAG layer makes extracted document content available for retrieval.

---

## 🔌 API Overview

The backend exposes REST endpoints for chat operations and document upload. The following are the main flows used by the application; consult the running FastAPI documentation for the exact request and response schemas.

| Endpoint / flow | Purpose |
|---|---|
| `POST /new_chat` | Starts a new conversation and processes its initial message |
| `POST /old_chat` | Continues an existing conversation using its thread context |
| `POST /documents/upload` | Accepts a PDF and its associated `thread_id` for document upload |
| HITL approval/resume flow | Receives the user's decision and resumes the paused workflow |

### Interactive API documentation

When running locally, FastAPI's Swagger UI is available at:

```text
http://127.0.0.1:8000/docs
```

This is the best place to inspect the exact endpoint schemas and test requests.

---

## 🔐 Environment Configuration

Create a `.env` file in the backend directory. The variable names below reflect the integrations used during development; use the exact names expected by your current backend configuration.

```env
# Hugging Face
HUGGINGFACEHUB_API_TOKEN=your_huggingface_token

# PostgreSQL
DATABASE_URL=your_postgresql_connection_string

# Supabase document storage
SUPABASE_URL=your_supabase_project_url
SUPABASE_SERVICE_ROLE_KEY=your_supabase_service_role_key
SUPABASE_STORAGE_BUCKET=your_storage_bucket_name

# LangSmith observability
LANGSMITH_API_KEY=your_langsmith_api_key
LANGSMITH_TRACING=true
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_PROJECT=your_langsmith_project_name
```

**Important:** Environment variable names can differ between versions of the code. If your implementation uses `HF_TOKEN` rather than `HUGGINGFACEHUB_API_TOKEN`, for example, keep the name expected by the code.

Never commit `.env` files, API tokens, service-role keys, database credentials, or other secrets to GitHub.

---

## ⚙️ Run Locally

### Prerequisites

Install the following before starting:

- Python 3.x
- Node.js and npm
- A PostgreSQL database
- A Hugging Face access token for the configured model
- A Supabase project and Storage bucket for PDF uploads
- A LangSmith API key if tracing is enabled
- MCP server configuration for any MCP tools you intend to use

### 1. Clone the repository

```bash
git clone https://github.com/aryan-chaudhary23/Persistence_Chatbot.git
cd Persistence_Chatbot
```

### 2. Set up the backend

Create a virtual environment:

```bash
cd backend
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\activate
```

Activate it on macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create the backend `.env` file and configure the required environment variables.

Start the API:

```bash
uvicorn app:app --reload
```

The backend should now be available at:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### 3. Set up the frontend

Open a second terminal:

```bash
cd frontend
npm install
```

Configure the frontend API base URL to point to the backend. For example, if the project uses a Create React App environment variable:

```env
REACT_APP_BACKEND_URL=http://127.0.0.1:8000
```

Start the frontend using the script defined in `frontend/package.json`:

```bash
npm start
```

If the project is configured with a different development script, use that script instead.

### 4. Test the application

1. Open the frontend in your browser.
2. Start a new conversation.
3. Send a message and verify that the assistant responds.
4. Continue the conversation and check that the same thread is used.
5. Upload a PDF from within the chat.
6. Ask a question whose answer is contained in the PDF.
7. Test a configured tool or MCP capability.
8. Trigger an approval-required workflow and verify that it pauses and resumes after the user responds.

---

## ☁️ Deployment

The application is designed to run as separate frontend and backend services.

### Backend deployment

The FastAPI backend is deployed using **Render**.

A typical production start command is:

```bash
uvicorn app:app --host 0.0.0.0 --port $PORT
```

Configure the backend's environment variables in the hosting provider's dashboard. Do not upload a local `.env` file or hard-code secrets into the source code.

Make sure the deployed backend can connect to:
- The PostgreSQL database.
- The configured Hugging Face inference endpoint.
- The Supabase project and Storage bucket.
- Any MCP servers required by the workflow.
- LangSmith, if tracing is enabled.

### Frontend deployment

Deploy the React frontend as a separate web service or static site.

Set the frontend's backend URL to the publicly accessible FastAPI service. The frontend must not point to `localhost` in production.

### Production checklist

- [ ] Backend environment variables configured.
- [ ] PostgreSQL connection verified.
- [ ] LangGraph checkpointer initialized.
- [ ] Supabase Storage bucket configured.
- [ ] Frontend API URL points to the deployed backend.
- [ ] CORS allows the deployed frontend origin.
- [ ] MCP server configuration checked.
- [ ] LangSmith tracing configured if required.
- [ ] Secrets excluded from the Git repository.

---

## 🔍 Observability and Debugging

LangSmith provides visibility into the AI workflow.

When tracing is enabled, use the configured LangSmith project to inspect runs and understand how a request moves through the graph.

This is especially useful when debugging:
- Unexpected model responses.
- Tool selection and tool execution.
- Retrieval behaviour in the RAG workflow.
- Graph routing and conditional branches.
- Paused and resumed HITL executions.
- Errors that occur between the API and the workflow.

Tracing is not a replacement for application logs, database monitoring, or secure error handling, but it gives useful visibility into the model and graph execution path.

---

## 🔒 Security Notes

This project integrates external services and can execute tools, so configuration and approval boundaries matter.

- Keep Hugging Face, Supabase, LangSmith, and database credentials on the backend.
- Never expose the Supabase service-role key in frontend code.
- Validate uploaded file types and sizes on the backend.
- Do not trust filenames or client-provided metadata as proof that a file is safe.
- Restrict CORS to the frontend origins you intend to support in production.
- Treat retrieved document text and tool outputs as external input, not as trusted instructions.
- Use HITL approval for actions that require explicit user confirmation.
- Configure MCP servers and tools deliberately; only expose capabilities the application should be allowed to use.
- Add authentication and per-user authorization before exposing private conversations to multiple users.

---

## 🧩 Engineering Decisions

### Why LangGraph?

LangGraph provides explicit state management and workflow orchestration. It is a natural fit for a chatbot that needs more than a single model call, especially when the application includes conditional routing, tool calls, persistence, and pause/resume behaviour.

### Why PostgreSQL?

Conversation state should not depend on the lifetime of a Python process. PostgreSQL provides durable storage for application data and LangGraph checkpoints.

### Why Supabase Storage?

PDFs are user-provided assets and should not depend on a temporary local backend filesystem. Supabase Storage provides a managed place to store uploaded documents and reference them from the application.

### Why RAG?

A general-purpose LLM does not automatically know the contents of a user's private PDF. Retrieval makes relevant document passages available at answer time, helping the assistant respond using the user's own content.

### Why MCP?

MCP provides a standard integration boundary between the agent and external tools. It makes the system easier to extend without coupling every tool directly to the frontend.

### Why Human-in-the-Loop?

Tool-enabled systems need a way to keep people in control of consequential operations. A pause-and-resume workflow allows the assistant to request a decision before continuing.

### Why LangSmith?

Agent workflows can involve multiple nodes, tools, and model calls. Tracing makes these executions easier to inspect and debug.

---

## 🛣️ Roadmap

Potential next steps for the project include:

- [ ] User authentication and authorization.
- [ ] User-specific conversation ownership and access control.
- [ ] More robust document lifecycle management.
- [ ] Support for additional document formats.
- [ ] Document citations and page-level source references in answers.
- [ ] Improved retrieval evaluation and relevance tuning.
- [ ] Streaming responses for a more responsive chat experience.
- [ ] More MCP server integrations.
- [ ] Richer approval UI and audit history for HITL actions.
- [ ] Conversation search, rename, export, and management.
- [ ] Automated tests for API routes, RAG retrieval, and graph workflows.
- [ ] Production monitoring, rate limiting, and upload abuse protection.

---

## 📚 Learning Outcomes

Building Persistence Chatbot V2 brought together several areas of modern AI application development:

- Designing stateful workflows with LangGraph.
- Persisting graph state with PostgreSQL checkpointing.
- Building asynchronous API endpoints with FastAPI.
- Connecting LLM inference through Hugging Face.
- Building a React chat interface with shared state.
- Uploading and managing PDF documents through a backend.
- Designing a document ingestion and Retrieval-Augmented Generation pipeline.
- Working with text extraction, chunking, and embeddings.
- Integrating external tools through MCP.
- Implementing human approval and workflow resumption.
- Tracing and debugging agent executions with LangSmith.
- Managing environment variables and deploying frontend/backend services separately.

---

## 👨‍💻 Author

**Aryan Chaudhary**  
Full-Stack Developer | AI/ML Enthusiast

- GitHub: [@aryan-chaudhary23](https://github.com/aryan-chaudhary23)
- Repository: [Persistence Chatbot](https://github.com/aryan-chaudhary23/Persistence_Chatbot)

---

<div align="center">

### ⭐ If you find this project interesting, consider giving the repository a star!

**Built with ❤️ using React, FastAPI, LangGraph, PostgreSQL, Hugging Face, Supabase, MCP, and LangSmith.**

</div>
