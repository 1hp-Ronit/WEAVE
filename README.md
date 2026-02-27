# 🗄️ Prompt2Dataset

> **Turn a single sentence into a live, queryable, self-updating enterprise database — fully automated.**

Prompt2Dataset is an AI-powered data pipeline that lets companies describe the data they need in plain English. A multi-agent system then autonomously finds the best sources on the web, scrapes them, structures the raw content into a clean schema using a local LLM, stores everything in a hybrid SQL + vector database, and keeps it automatically refreshed — all exposed through a REST API.

No data engineers. No manual pipelines. Just a prompt.

---

## 🎯 The Problem

Companies constantly need niche, up-to-date datasets — competitor pricing, job market data, regulatory filings, industry news, government procurement listings. Building and maintaining these data pipelines is expensive, slow, and requires specialized engineering talent. Existing data vendors sell generic datasets that rarely match a company's exact needs.

## 💡 The Solution

Prompt2Dataset eliminates the pipeline entirely. A company describes what they need:

> *"Track software engineering job listings from US federal government sites"*

And within minutes they have a structured, queryable, auto-refreshing dataset — with semantic search, SQL filtering, and a REST API ready to plug into their products.

---

## ✨ Key Features

- **Natural language to dataset** — describe your data need in plain English, get back a fully structured database
- **Auto-schema generation** — the LLM designs the right schema for your data (fields, types, relationships) automatically
- **Hybrid search** — query your data with SQL filters (exact matches) or semantic search (meaning-based) simultaneously
- **Self-updating** — APScheduler re-runs the pipeline every 24 hours to keep data fresh without any human intervention
- **Fully local LLM** — all AI inference runs on-device via Ollama; no data leaves your infrastructure
- **REST API** — every dataset is instantly accessible via a clean FastAPI endpoint, ready to integrate into any product
- **Background processing** — dataset creation is non-blocking; poll for status while the pipeline runs

---

## 🏗️ Architecture

```
                        ┌─────────────────────────────────────┐
                        │           Company Prompt             │
                        │  "Job listings from .gov sites"      │
                        └──────────────────┬──────────────────┘
                                           │
                                           ▼
                        ┌─────────────────────────────────────┐
                        │         LangGraph Meta-Agent         │
                        │                                      │
                        │  ┌─────────┐      ┌──────────────┐  │
                        │  │ Planner │─────▶│ URL Discovery│  │
                        │  └─────────┘      └──────┬───────┘  │
                        │                          │           │
                        │                          ▼           │
                        │                   ┌──────────┐       │
                        │                   │  Crawler │       │
                        │                   └──────┬───┘       │
                        │                          │           │
                        │                          ▼           │
                        │                   ┌──────────┐       │
                        │                   │Extractor │       │
                        │                   └──────┬───┘       │
                        │                          │           │
                        │                          ▼           │
                        │                   ┌──────────┐       │
                        │                   │  Store   │       │
                        │                   └──────────┘       │
                        └─────────────────────────────────────┘
                                           │
                  ┌────────────────────────┼──────────────────────┐
                  ▼                        ▼                       ▼
         ┌────────────────┐    ┌──────────────────┐    ┌─────────────────┐
         │   SQLite DB    │    │    ChromaDB       │    │   FastAPI       │
         │ (SQL queries + │    │ (semantic search) │    │ (REST API)      │
         │  filtering)    │    │                   │    │                 │
         └────────────────┘    └──────────────────┘    └─────────────────┘
                                                                  │
                                                       ┌──────────▼──────────┐
                                                       │   APScheduler       │
                                                       │ (auto-refresh 24h)  │
                                                       └─────────────────────┘
```

### Agent Pipeline Steps

| Step | What Happens |
|------|-------------|
| **Plan** | LLM generates targeted search queries and auto-designs a JSON schema for the dataset |
| **Discover** | Jina AI Search finds the best URLs across the web for each query |
| **Crawl** | Jina AI Reader converts every URL (HTML, PDF, JS-rendered) into clean markdown |
| **Extract** | Local LLM reads the markdown and extracts structured records matching the schema |
| **Store** | Records are written to SQLite (structured queries) and ChromaDB (semantic search) |
| **Refresh** | APScheduler re-runs the pipeline on a configurable interval to keep data current |

---

## 🛠️ Tech Stack

| Layer | Tool | Why |
|-------|------|-----|
| Agent Orchestration | [LangGraph](https://github.com/langchain-ai/langgraph) | Stateful multi-step agent graph with retry logic |
| URL Discovery | [Jina AI Search](https://jina.ai) | High-quality search results with structured metadata |
| Web Extraction | [Jina AI Reader](https://jina.ai) | Converts any URL (incl. PDFs, JS sites) to clean markdown |
| LLM Inference | [Ollama](https://ollama.com) + phi3:mini | Fully local, no data leaves the machine |
| Relational DB | SQLite | Zero-config, swappable to Postgres in one line |
| Vector DB | [ChromaDB](https://www.trychroma.com) | Fast local semantic search with embeddings |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) | Lightweight, runs on CPU |
| API Layer | [FastAPI](https://fastapi.tiangolo.com) | Async, auto-documented, production-ready |
| Scheduler | APScheduler | Background refresh jobs without a separate service |

---

## 🚀 Quickstart

### Prerequisites
- Python 3.11+
- [Ollama](https://ollama.com/download) installed and running
- Jina AI API key — free tier at [jina.ai](https://jina.ai)

### 1. Pull the LLM

```bash
ollama pull phi3:mini
```

### 2. Clone and set up

```bash
git clone https://github.com/YOUR_USERNAME/prompt2dataset.git
cd prompt2dataset

python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Mac/Linux

pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set:
```env
JINA_API_KEY=jina_your_key_here   # required
OLLAMA_MODEL=phi3:mini
OLLAMA_TIMEOUT=180
```

### 4. Verify setup

```bash
python debug_pipeline.py
```

All 6 steps should pass. This confirms Ollama, Jina, and the database are all working.

### 5. Start the API

```bash
uvicorn api.main:app --reload --port 8000
```

Visit **[http://localhost:8000/docs](http://localhost:8000/docs)** for the interactive API explorer.

---

## 📡 API Reference

### Create a Dataset
```bash
POST /datasets/create
```
```json
{ "prompt": "Track software engineering job listings from US federal government sites" }
```
```json
{ "dataset_id": "abc-123", "status": "queued", "message": "Poll /datasets/abc-123/status for updates." }
```

### Check Pipeline Status
```bash
GET /datasets/{dataset_id}/status
```
```json
{ "pipeline_status": "done", "records_in_db": 47, "error": null }
```

### Browse Records (Paginated)
```bash
GET /datasets/{dataset_id}/records?limit=20&offset=0
```

### Filter Records
```bash
GET /datasets/{dataset_id}/records?filter={"location":"remote"}
```

### Semantic Search
```bash
GET /datasets/{dataset_id}/search?q=software+engineer+remote&n=10
```

### View Auto-Generated Schema
```bash
GET /datasets/{dataset_id}/schema
```

### Trigger Manual Refresh
```bash
POST /datasets/{dataset_id}/refresh
```

### List All Datasets
```bash
GET /datasets
```

### Delete a Dataset
```bash
DELETE /datasets/{dataset_id}
```

---

## 💼 Example Use Cases

| Company Type | Prompt | Dataset Created |
|-------------|--------|----------------|
| Recruitment firm | *"Software engineering jobs from US federal government .gov sites"* | Structured job listings with title, department, salary, location, deadline |
| Legal tech | *"Recent FTC enforcement actions and settlements"* | Case records with date, parties, violation type, penalty amount |
| Supply chain | *"US port delays and shipping disruption reports"* | Incident records with port, date, cause, estimated delay |
| Market research | *"SaaS product launches and funding announcements"* | Company records with product, funding round, amount, investors |
| Compliance | *"OSHA workplace safety violations and fines"* | Violation records with company, date, standard cited, penalty |

---

## 📁 Project Structure

```
prompt2dataset/
├── agent/
│   ├── orchestrator.py     # LangGraph graph — wires all pipeline steps together
│   ├── planner.py          # Prompt → search queries + schema
│   └── state.py            # Typed agent state definition
├── scraper/
│   ├── jina_client.py      # Jina Search (URL discovery) + Reader (page → markdown)
│   └── crawler.py          # Concurrent multi-URL crawler with rate limiting
├── extractor/
│   ├── ollama_client.py    # Streaming Ollama client with timeout + retry
│   ├── schema_generator.py # LLM-powered JSON schema designer
│   └── extractor.py        # Markdown → structured records (chunked)
├── database/
│   ├── sql_store.py        # Dynamic SQLite tables (one per dataset)
│   ├── vector_store.py     # ChromaDB collections for semantic search
│   └── db_manager.py       # Unified interface — rest of app talks only to this
├── api/
│   ├── main.py             # FastAPI app with lifespan, CORS, health check
│   └── routes/
│       ├── datasets.py     # Dataset CRUD + background pipeline trigger
│       └── query.py        # Records, semantic search, schema endpoints
├── scheduler/
│   └── refresh_agent.py    # APScheduler background refresh jobs
├── config/
│   └── settings.py         # Pydantic settings — all config via .env
├── utils/
│   └── logger.py           # Structured logging (structlog)
├── tests/
│   ├── test_scraper.py
│   ├── test_extractor.py
│   └── test_api.py
├── debug_pipeline.py       # Step-by-step diagnostic runner
├── .env.example
├── requirements.txt
└── README.md
```

---

## ⚙️ Configuration

All settings are controlled via `.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `JINA_API_KEY` | — | **Required.** Get free at jina.ai |
| `OLLAMA_MODEL` | `phi3:mini` | Any model from `ollama list` |
| `OLLAMA_TIMEOUT` | `180` | Seconds per LLM call. Increase for larger models |
| `MAX_PAGES_PER_RUN` | `20` | URLs scraped per pipeline run |
| `REFRESH_INTERVAL_HOURS` | `24` | How often datasets auto-refresh |
| `SQLITE_DB_PATH` | `./data/prompt2dataset.db` | SQLite file location |
| `CHROMA_DB_PATH` | `./data/chromadb` | ChromaDB persistence directory |
| `API_PORT` | `8000` | FastAPI server port |

---

## 🔮 Roadmap

- [ ] Multi-tenant support with API key authentication
- [ ] Postgres backend for production scale
- [ ] Webhook notifications when refresh completes
- [ ] Dataset versioning and change diffs
- [ ] Cloud deployment (Docker + Railway/Render one-click)
- [ ] Support for structured data sources (CSV, APIs, RSS feeds)
- [ ] Web UI dashboard for non-technical users

---

## 👥 Built For

This project was built as a hackathon submission. The core insight: **data engineering is a solved problem for generic datasets, but companies constantly need niche, fresh, custom data** — and no tool today lets them get it without writing code. Prompt2Dataset bridges that gap.

---

## 📄 License

MIT
