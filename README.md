# 📚 Survey Paper Assistant (RAG Academic Platform)

A guided, chatbot-style web application that helps first-time academic writers go from **"I have 10 PDFs and no idea what to do"** to **"I have a structured, reviewed survey paper draft."**

Upload research papers, and the assistant uses Retrieval-Augmented Generation (RAG) to generate a grounded outline, summarize each paper, synthesize themes across papers, review your draft, and answer follow-up questions, all scoped to your project's own documents.

---

## ✨ Features

| Module | What it does |
| --- | --- |
| **Project Management** | Create, rename, archive, delete projects. Each project keeps its own papers, outline, summaries, review history, and chat history. |
| **Paper Upload & Ingestion** | Bulk-upload PDFs. Extracts text, title, authors, abstract, and section headers, with per-file status (Queued → Processing → Ready / Failed). |
| **Structure Generator** | Generates a survey-paper outline (Introduction, Background, Taxonomy, Comparative Analysis, Open Challenges, etc.) grounded in the themes found in *your* papers. Fully editable and regenerable. |
| **Summarization** | Per-paper summaries (problem, method, findings, limitations) plus a combined cross-paper synthesis (themes, agreements/disagreements, gaps), with traceability back to sources. |
| **Draft Review** | Upload your draft and get a structured issue list covering missing sections, logical flow, citation usage, clarity, and similarity to your source papers. Each issue has a location, type, severity, and suggested fix. |
| **Conversational Interface** | A persistent, per-project chat with access to all papers, summaries, outline, and review results. |
| **Export** | Export outline, summaries, and review results as PDF / DOCX / Markdown. |

---

## 🏗️ Architecture

```mermaid
flowchart TB
    %% ---------- Client ----------
    subgraph Client["🖥️ Frontend (static/)"]
        direction TB
        UI_Dash["Dashboard<br/>(Projects)"]
        UI_Work["Project Workspace<br/>Papers · Outline · Summaries · Review · Chat"]
    end

    %% ---------- API ----------
    subgraph API["⚙️ Backend (FastAPI + Uvicorn)"]
        direction TB
        Server["backend.server:app<br/>REST API"]
        PM["Project Manager"]
        ING["Ingestion Service<br/>PDF parsing · metadata extraction"]
        CHUNK["Chunker &<br/>Embedder"]
        RET["Retriever<br/>(semantic search)"]
        GEN["Generation Services"]
        subgraph GEN_SVC[" "]
            direction LR
            OUT["Outline<br/>Generator"]
            SUM["Summarizer"]
            REV["Draft Reviewer"]
            CHAT["Chat Engine"]
        end
        EXP["Export Service<br/>PDF · DOCX · MD"]
    end

    %% ---------- Storage ----------
    subgraph Storage["💾 Storage"]
        direction LR
        FS[("Uploaded PDFs<br/>& Drafts")]
        VDB[("Vector Store<br/>(embeddings)")]
        DB[("Project DB<br/>outline · summaries ·<br/>reviews · chat history")]
    end

    %% ---------- External ----------
    LLM{{"🤖 LLM Provider<br/>(API key via .env)"}}
    EMB{{"Embedding Model"}}

    %% ---------- Flows ----------
    UI_Dash --> Server
    UI_Work --> Server
    Server --> PM
    Server --> ING
    Server --> GEN
    Server --> EXP

    PM <--> DB

    ING --> FS
    ING --> CHUNK
    CHUNK --> EMB
    CHUNK --> VDB
    ING --> DB

    GEN --> RET
    RET <--> VDB
    OUT --> LLM
    SUM --> LLM
    REV --> LLM
    CHAT --> LLM
    GEN --> DB

    EXP --> DB
    EXP --> FS

    classDef client fill:#E3F2FD,stroke:#1976D2,color:#0D47A1;
    classDef api fill:#FFF3E0,stroke:#F57C00,color:#E65100;
    classDef store fill:#E8F5E9,stroke:#388E3C,color:#1B5E20;
    classDef ext fill:#F3E5F5,stroke:#7B1FA2,color:#4A148C;
    class UI_Dash,UI_Work client;
    class Server,PM,ING,CHUNK,RET,GEN,OUT,SUM,REV,CHAT,EXP api;
    class FS,VDB,DB store;
    class LLM,EMB ext;
```

### RAG pipeline (data flow)

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant F as Frontend
    participant B as Backend API
    participant I as Ingestion
    participant V as Vector Store
    participant L as LLM

    Note over U,L: 1. Ingestion
    U->>F: Upload PDFs
    F->>B: POST /upload
    B->>I: Parse PDF → text + metadata
    I->>V: Chunk → embed → store
    I-->>B: Status: Ready / Failed
    B-->>F: Per-file ingestion status

    Note over U,L: 2. Retrieval-Augmented Generation
    U->>F: "Generate outline" / "Summarize" / Ask question
    F->>B: Request (scoped to project)
    B->>V: Retrieve top-k relevant chunks
    V-->>B: Context chunks + source refs
    B->>L: Prompt = instructions + retrieved context
    L-->>B: Grounded response
    B-->>F: Result with source references
    F-->>U: Editable output + links to source papers

    Note over U,L: 3. Draft review
    U->>F: Upload draft
    F->>B: POST /review
    B->>V: Compare draft against source chunks
    B->>L: Evaluate structure, flow, citations, clarity
    L-->>B: Issues (location, type, severity, fix)
    B-->>F: Structured review report
```

> **Note:** The diagrams reflect the design described in [`PRD.md`](./PRD.md) and the entrypoint in `run.py` (FastAPI app served via Uvicorn at `backend.server:app`). Component names inside `backend/` (e.g., vector store, embedding model, LLM provider) are logical roles. Update them to match your concrete implementation (e.g., ChromaDB / FAISS, SQLite / PostgreSQL, OpenAI / Gemini).

---

## 📁 Project Structure

```
RAG/
├── backend/          # FastAPI app, ingestion, retrieval, generation logic
├── data/             # Stored data (uploads, indexes, project data)
├── static/           # Frontend assets (UI)
├── tests/            # Test suite
├── PRD.md            # Product Requirements Document
├── abstract.tex      # Project abstract (LaTeX source)
├── abtract.pdf       # Project abstract (PDF)
├── run.py            # Application entrypoint
└── .gitignore
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.9+
- An API key for your LLM provider

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/devagrawal-24/RAG.git
cd RAG

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt  # if present; otherwise install fastapi, uvicorn, python-dotenv, etc.
```

### Configuration

Create a `.env` file in the project root (loaded automatically via `python-dotenv`):

```env
# Example, adjust to the provider you use
LLM_API_KEY=your_api_key_here
```

### Run

```bash
python run.py
```

Then open **http://127.0.0.1:8000** in your browser.

The server runs with `reload=True`, so code changes are picked up automatically during development.

---

## 🧪 Testing

```bash
pytest tests/
```

The PRD's QA plan covers unit tests (PDF parsing, metadata extraction, outline/summarization pipelines, review engine, project CRUD), integration flows (create project → upload → outline → summaries → review → export), and edge-case / failure-mode suites.

---

## 🛡️ Edge Cases & Reliability

Designed to handle, among others:

- Non-PDF, scanned (no text), password-protected, corrupted, or very large PDFs
- Duplicate or off-topic papers, and non-English papers (flagged as unsupported in v1)
- Empty or citation-free drafts, and drafts unrelated to the uploaded papers
- LLM timeouts (retry, never fake results), context-window overflow, storage write failures
- Concurrent tab edits, network drops mid-upload, mid-operation project deletion

See Sections 6 and 7 of [`PRD.md`](./PRD.md) for the full list.

---

## 🗺️ Scope (v1)

**In scope:** simple survey/review papers · English only · PDF paper input

**Out of scope:** original-research papers and theses · non-English papers · citation-network analysis · real-time multi-user collaboration · Turnitin-grade plagiarism detection

---

## 📊 Success Metrics

- % of new users completing *create project → generate outline* in their first session
- Average number of review cycles before a draft is considered ready
- User-rated usefulness of summaries and outlines
- Failure rate per 100 paper uploads

---

## 📄 Documentation

- [`PRD.md`](./PRD.md): full product requirements, edge cases, failure handling, and QA plan
- [`abtract.pdf`](./abtract.pdf) / [`abstract.tex`](./abstract.tex): project abstract

---

## 🤝 Contributing

Contributions, issues, and feature requests are welcome. Fork the repo, create a feature branch, and open a pull request.

## 📜 License

This project is licensed under the **MIT License** - see the [LICENSE](LICENSE) file for details.


---

<p align="center">Built to make a first survey paper a lot less intimidating.</p>