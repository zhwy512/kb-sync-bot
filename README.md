# kb-sync-bot

Automated knowledge-base scraping and delta sync pipeline for RAG, built with Python, Gemini File Search, Docker, and GitHub Actions.

```text
Zendesk Help Center API ──► scraper.py (49 .md) ──► uploader.py (SHA-256 delta)
                                                           │
                                                           ▼
GitHub Actions (00:00 UTC) ◄── main.py (Docker)     Gemini FileSearchStore
                                                           │
                                                           ▼
                                       test_assistant.py (Multi-turn RAG CLI)

```

## Features

- **Scrape & Clean (`scraper.py`)**: Fetches published English articles from Zendesk Help Center APIs (`/articles.json` + YouTube search coverage), deduplicates by article ID, converts callout tables into blockquotes, strips boilerplate/images, and outputs **49 clean Markdown files** to `data/articles/` while preserving sync metadata in `data/state.json`.
- **Delta Vector Sync (`uploader.py`)**: Computes SHA-256 hashes per article to upload only **new** or **updated** files to Gemini `FileSearchStore` (`fileSearchStores/kbsyncstore-l4kvvo1ela8g`). Deletes outdated remote documents (`force=True`) before re-uploading updated versions to prevent duplicate chunks.
- **Automated Daily Pipeline (`main.py`)**: Runs scrape → delta sync in one step with UTC timestamps, runtime metrics, and non-zero exit code on failure.
- **Interactive Assistant (`test_assistant.py`)**: Queries the vector store using `gemini-helium` and the `file_search` tool with the required customer-support system prompt. Supports both **multi-turn interactive chat** (persisting context via `previous_interaction_id`) and **single-query CLI mode**.

## Architecture & Design Decisions

- **Chunking & Embeddings**: Uses `models/gemini-embedding-2` with `white_space_config` (`max_tokens_per_chunk: 500`, `max_overlap_tokens: 50`)—within Gemini File Search's 512-token chunk limit—to preserve full procedural steps (e.g., numbered setup guides) without splitting instructions mid-context. _(Note: Gemini File Search handles chunking server-side and does not return per-chunk counts in the upload response, so pipeline logs track embedded file counts.)_
- **Why API Script (`test_assistant.py`) instead of AI Studio UI**: Google AI Studio's web UI does not attach pre-created API `fileSearchStores/*` resources directly; querying via `test_assistant.py` guarantees 100% API-based RAG without bypassing the mandatory API upload requirement.
- **SHA-256 Hashing vs. Zendesk Incremental API**: Chosen for simplicity and resilience—Zendesk's `updated_at` timestamp can change for non-content edits, whereas content hashing guarantees we only re-embed when the cleaned Markdown actually changes (while leaving room to adopt `/incremental/articles.json?start_time=` as the KB grows).
- **GitHub Actions over VPS**: Zero infrastructure cost, built-in secrets management (`GEMINI_API_KEY`), native cron scheduling (`0 0 * * *` UTC), and public auditable run logs.

## Quickstart (Local)

```bash
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.sample .env   # Add your GEMINI_API_KEY

python main.py                                    # Run full scrape + delta sync pipeline
python test_assistant.py                          # Interactive multi-turn chat
python test_assistant.py "How do I add a YouTube video?"  # Single-query CLI mode

```

## Run with Docker

```bash
docker build -t kb-sync-bot .
docker run --rm --env-file .env kb-sync-bot

```

## Daily Job & Logs

- **Schedule**: Daily at `00:00 UTC` via `.github/workflows/daily-sync.yml` (plus manual `workflow_dispatch`).
- **Latest Successful Run (`#2`)**: [Daily KB Sync #2 — Success (27s)](https://github.com/zhwy512/kb-sync-bot/actions/runs/51296256531) (`Added: 0 | Updated: 0 | Skipped: 49 | Failed: 0`, exit `0`)

## Sanity Check Proofs

### 1. In-Scope RAG & Multi-Turn Context

![RAG and Multi-Turn Context](assets/sanity-check-rag.PNG)

### 2. Multi-Doc Citation & Out-of-Scope Guardrail

![Multi-Doc and Out-of-Scope Guardrail](assets/sanity-check-guardrail.PNG)
