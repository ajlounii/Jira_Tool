# Jira Ticket Packager

Enterprise-oriented **ETL service** that pulls a Jira ticket (issue, comments, attachments), extracts **raw text** from every source, and produces a single **AI-ready package** file for downstream agents (RAGFlow, document generation, compliance review).

This project intentionally implements **Steps 1–3 only** (fetch → download → extract → package). It does **not** run LLM analysis, requirement extraction, or document generation inside this codebase. Those are **Steps 4–5** and are expected to run in **RAGFlow** (or another agent platform) using `ticket_raw_package.json` as input.

---

## Vision

### Problem

Banking and enterprise Jira tickets often mix:

- Long comment threads with approvals, test cycles, and compliance notes
- BRDs, PDFs, Word docs, spreadsheets
- UI wireframe screenshots and email threads (`.eml` / `.msg`)

Downstream AI workflows need **one structured, faithful raw input**—not ad-hoc copy/paste from Jira—and engineering teams need **audit metadata** (hashes, dedupe, download status) separate from what the LLM sees.

### Goal

Build a reliable **engineering layer** that:

1. Connects to Jira Cloud or Server/Data Center
2. Downloads and deduplicates attachments
3. Extracts text (and optional structured image understanding)
4. Emits a **lean** `ticket_raw_package.json` optimized for LLM consumption
5. Exposes the same pipeline via **CLI** and **HTTP API**, with optional **webhook** delivery to RAGFlow

### Design principles

| Principle | Meaning |
|-----------|---------|
| **No LLM in core pipeline** | Steps 1–3 are deterministic ETL; vision calls are optional and isolated |
| **Fail soft per attachment** | One bad file must not abort the whole ticket |
| **Separation of concerns** | LLM package vs engineering manifest vs run report |
| **Human-readable Jira fields** | `customfield_*` IDs mapped to display names in `ticket.custom_fields` |
| **Modular extractors** | New file types = new extractor class + factory registration |

---

## End-to-end pipeline (5 steps)

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────────────┐
│   Jira      │────▶│  This project    │────▶│  RAGFlow / agents   │
│   ticket    │     │  Steps 1–3       │     │  Steps 4–5          │
└─────────────┘     └──────────────────┘     └─────────────────────┘
                           │
                           ▼
              ticket_raw_package.json
              attachments_manifest.json
              extraction_report.json
```

| Step | Name | Owner | Status |
|------|------|-------|--------|
| **1** | Fetch issue, comments, attachment metadata | This project | **Done** |
| **2** | Download, dedupe, manifest | This project | **Done** |
| **3** | Extract text → `sources[]`, build package | This project | **Done** |
| **4** | Agent analysis (requirements, decisions, risks, gaps) | **RAGFlow** | Not in this repo |
| **5** | Final context / Word doc from template | **RAGFlow** | Not in this repo |

The `agents/` package is a **placeholder** for future in-repo work; production intent is RAGFlow for Steps 4–5.

---

## What it produces

For ticket key `SCRUM-5` (example):

```
output/
  SCRUM-5/
    raw/
      attachments/          # Downloaded files (optional retention)
    extracted/              # One .txt per source (optional)
    ticket_raw_package.json # Primary handoff to LLM / RAGFlow
    attachments_manifest.json
    extraction_report.json
    run.log
```

### `ticket_raw_package.json` (LLM-facing)

**Purpose:** Single file for RAGFlow agents to generate BRDs, summaries, gap analysis, or Word documents from a template.

**Top-level shape:**

```json
{
  "ticket": { ... },
  "sources": [ ... ],
  "metadata": { "comments_count": 3 }
}
```

**Important:** This file must **not** contain `attachments_manifest` or `extraction_report`. Those are separate files. The writer strips them even if upstream code accidentally adds them.

#### `ticket` object

| Field | Description |
|-------|-------------|
| `key`, `id` | Jira issue key and internal id |
| `summary`, `description` | Core text |
| `issue_type`, `status`, `priority` | Workflow metadata |
| `created`, `updated` | Timestamps |
| `reporter`, `assignee` | Display names |
| `labels` | Array of label strings |
| `custom_fields` | Map of **human-readable** custom field names → values (e.g. `"Security Lead": "Layla"`) |

#### `sources[]` entries

Each source is one unit of evidence:

| `source_type` | Origin |
|---------------|--------|
| `jira_description` | Issue description |
| `jira_comment` | One comment |
| `attachment` | One attachment after extraction |

Common fields: `source_id` (`SRC_001`, …), `title`, `author`, `created`, `updated`, `text`, `metadata`.

**Attachment sources** use **minimal** `metadata` (no URLs, paths, or SHA256 in the LLM file):

| Field | When present |
|-------|----------------|
| `attachment_id` | Always |
| `extraction_status` | `ok`, `empty`, `unsupported`, `error` |
| `extraction_error` | On failure |
| `page_count` | PDFs |
| `vision_status`, `vision`, `vision_summary` | Image mode `vision` |
| `ui_pipeline_status`, `ui_pipeline_error` | Image mode `ui` (placeholder) |

Attachment `text` typically contains:

- OCR text for images
- Extracted document body for PDF/DOCX/etc.
- Optional `[vision_output]` block (full vision JSON) when `VISION_APPEND_TO_TEXT=true`

### `attachments_manifest.json` (engineering / audit)

Per-attachment record including:

- `attachment_id`, `filename`, `created`, `author`, `mimeType`, `size`
- `content_url`, `local_path`, `sha256`
- `status`: `downloaded` | `skipped`
- `reason`: `superseded` | `duplicate_hash` | `download_failed` | null

Use this for debugging, compliance, and “why was this file skipped?”—not for feeding the main LLM agent.

### `extraction_report.json` (run summary)

```json
{
  "ticket_key": "SCRUM-5",
  "total_sources": 20,
  "total_attachments_found": 18,
  "total_attachments_downloaded": 18,
  "total_attachments_skipped": 1,
  "errors": []
}
```

`errors[]` holds per-stage failures (`get_issue`, `extract_attachment`, etc.) without failing the whole job when possible.

---

## Architecture

```
jira_ticket_packager/
├── main.py                 # CLI entrypoint
├── api.py                  # FastAPI app (async jobs + webhook)
├── packager.py             # Orchestration (package_ticket)
├── config.py               # Settings from environment
├── jira_client/
│   └── client.py           # Jira REST v2, auth, retries
├── attachments/
│   ├── downloader.py
│   ├── deduplicator.py     # Latest-by-filename + SHA256 dedupe
│   └── manifest.py
├── extractors/
│   ├── factory.py
│   ├── pdf_extractor.py
│   ├── docx_extractor.py
│   ├── excel_extractor.py
│   ├── text_extractor.py   # txt, csv, json, xml (+ chardet)
│   ├── image_extractor.py  # OCR + optional vision / ui placeholder
│   └── email_extractor.py  # .eml, .msg
├── builders/
│   ├── source_builder.py
│   └── package_builder.py
├── utils/
│   ├── openai_vision.py    # OpenAI-compatible vision API
│   ├── retention.py
│   ├── logging_config.py
│   └── files.py, hashing.py
└── agents/                 # Placeholder (Steps 4–5 not implemented here)
```

### Processing flow (`package_ticket`)

1. Optional **retention cleanup** (`RETENTION_DAYS`)
2. **GET** issue (`fields=*all`, `expand=renderedFields,names`)
3. **GET** all comments (paginated)
4. Build sources for description + each comment
5. List attachments from issue fields
6. **Dedupe by filename** → keep latest `created` per filename (`superseded` skipped)
7. **Download** selected attachments to `raw/attachments/`
8. **Dedupe by SHA256** → skip byte-identical files (`duplicate_hash`)
9. **Extract** each unique file via `ExtractorFactory`
10. **Build** LLM package + write three JSON files (+ optional `extracted/*.txt`)
11. Optionally **delete** raw files if `KEEP_RAW_ATTACHMENTS=false`

### Supported attachment types

| Type | Extensions | Library / notes |
|------|------------|-----------------|
| PDF | `.pdf` | `pypdf` |
| Word | `.docx` | `python-docx` |
| Excel | `.xlsx` | `openpyxl` |
| Text | `.txt`, `.csv`, `.json`, `.xml` | `chardet` for encoding |
| Images | `.png`, `.jpg`, `.jpeg` | Pillow + Tesseract OCR; optional vision |
| Email | `.eml` | Python `email` |
| Email | `.msg` | `extract-msg` (optional install) |

Unknown extensions fall back to text extraction with best-effort decoding.

### Image analysis modes (`IMAGE_ANALYSIS_MODE` or API `image_mode`)

| Mode | Behavior |
|------|----------|
| `ocr` | Tesseract OCR only (default) |
| `vision` | OCR first, then OpenAI-compatible `/v1/chat/completions` with image; stores structured JSON in `metadata.vision` and deterministic `metadata.vision_summary` |
| `ui` | OCR + **placeholder** for future deterministic UI/flow pipeline (not implemented) |

Vision prompt default asks for JSON: `screens`, `elements`, `interactions`, `notes`. The model’s `notes` field is **part of structured vision output**, not a separate summarization step in this service.

---

## Prerequisites

- **Python 3.10+** (3.11+ recommended)
- **Network** access to your Jira instance (and vision API if used)
- **Tesseract OCR** (for images when OCR enabled):
  - Windows: install [UB-Mannheim Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) or set `TESSERACT_CMD` to `tesseract.exe`
  - Linux: `apt install tesseract-ocr` (or equivalent)
- **Jira credentials** with read access to issues, comments, and attachments

---

## Setup (new machine / CI / another developer or AI)

All commands assume working directory: **`jira_ticket_packager/`** (the folder containing `main.py` and `api.py`).

### 1. Clone and install Python dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` (never commit real secrets). Minimum for Jira Cloud:

```ini
JIRA_BASE_URL=https://your-domain.atlassian.net
JIRA_EMAIL=you@example.com
JIRA_API_TOKEN=your_api_token
```

For Jira Server/Data Center, use PAT instead:

```ini
JIRA_BASE_URL=https://jira.company.com
JIRA_PAT=your_personal_access_token
```

Leave `JIRA_EMAIL` / `JIRA_API_TOKEN` empty when using PAT.

### 3. Verify CLI packaging

```bash
python main.py --ticket SCRUM-5
```

Exit code `0` = success; `2` = completed with errors in `extraction_report.json`.

### 4. Run HTTP API (optional)

Development:

```bash
python -m uvicorn api:app --host 0.0.0.0 --port 8000
```

Production-style (example):

```bash
gunicorn -k uvicorn.workers.UvicornWorker -w 2 -b 0.0.0.0:8000 api:app
```

Health check: `GET http://localhost:8000/health`

**After code changes:** restart the API process so it loads updated Python modules.

---

## CLI reference

```bash
python main.py --ticket <ISSUE_KEY> [options]
```

| Flag | Description |
|------|-------------|
| `--ticket` | Required. Jira key, e.g. `BT-86777`, `SCRUM-5` |
| `--output-dir` | Override `OUTPUT_DIR` from `.env` |
| `--log-level` | Override `LOG_LEVEL` (`DEBUG`, `INFO`, …) |
| `--no-ocr` | Skip image OCR (images will be `unsupported` or empty) |

Image mode for CLI follows `IMAGE_ANALYSIS_MODE` in `.env` (no separate CLI flag yet).

---

## HTTP API reference

### `POST /package`

Starts packaging **in a background thread** and returns immediately.

**Request body:**

```json
{
  "ticket": "SCRUM-5",
  "output_dir": null,
  "enable_ocr": true,
  "image_mode": "vision",
  "callback_url": null,
  "callback_file_field": "file",
  "callback_timeout_seconds": 60
}
```

| Field | Description |
|-------|-------------|
| `ticket` | Jira issue key |
| `output_dir` | Optional override for output folder |
| `enable_ocr` | If `false`, skip OCR on images |
| `image_mode` | `ocr` \| `vision` \| `ui` (overrides env `IMAGE_ANALYSIS_MODE`) |
| `callback_url` | Webhook URL; if omitted, uses `RAGFLOW_WEBHOOK_URL` from env |
| `callback_file_field` | Multipart field name (RAGFlow often expects `file`) |
| `callback_timeout_seconds` | HTTP timeout for webhook POST |

**Response (immediate):**

```json
{ "job_id": "9e8be3f1-803b-4d2d-85d5-cabfa0f00a49" }
```

Packaging may take **1–3+ minutes** for tickets with many images (vision API calls are sequential per image).

### `GET /jobs/{job_id}`

Poll until `status` is `completed` or `failed`.

**Example completed response:**

```json
{
  "job_id": "...",
  "status": "completed",
  "ticket": "SCRUM-5",
  "created_at": 1778071298.08,
  "started_at": 1778071298.09,
  "ended_at": 1778071459.61,
  "files": {
    "ticket_raw_package.json": "output\\SCRUM-5\\ticket_raw_package.json",
    "attachments_manifest.json": "output\\SCRUM-5\\attachments_manifest.json",
    "extraction_report.json": "output\\SCRUM-5\\extraction_report.json",
    "run.log": "output\\SCRUM-5\\run.log"
  },
  "extraction_report": { "ticket_key": "SCRUM-5", "total_sources": 20, "errors": [] },
  "callback": {
    "enabled": true,
    "url": "https://ragflow.example/webhook/...",
    "http_status": 200,
    "response_text": "..."
  },
  "error": null
}
```

**Integration pattern for RAGFlow:**

1. `POST /package` → get `job_id`
2. Poll `GET /jobs/{job_id}` every 2–5 seconds until `completed`
3. Use `files["ticket_raw_package.json"]` path **or** rely on webhook upload (below)
4. Pass that JSON file into your RAGFlow flow / agents (Step 4–5)

Alternatively, set `callback_url` (or `RAGFLOW_WEBHOOK_URL`) so this service **uploads** `ticket_raw_package.json` via `multipart/form-data` when the job finishes:

- File field: `callback_file_field` (default `file`)
- Form fields: `ticket`, `job_id`

Match the field names your RAGFlow webhook expects (verify in Postman first).

### Job storage limitation

Jobs are stored **in memory** only. Server restart loses job history. Completed files on disk remain valid.

---

## Environment variables

See `.env.example` for the full template.

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `JIRA_BASE_URL` | Yes | — | e.g. `https://company.atlassian.net` |
| `JIRA_EMAIL` | Cloud | — | Atlassian account email |
| `JIRA_API_TOKEN` | Cloud | — | API token from Atlassian account settings |
| `JIRA_PAT` | Server/DC | — | Personal access token (Bearer) |
| `JIRA_PROJECT_KEY` | No | — | Informational helper only |
| `OUTPUT_DIR` | No | `output` | Root output directory |
| `TIMEOUT` | No | `60` | HTTP timeout seconds (Jira + webhook) |
| `VERIFY_SSL` | No | `true` | Set `false` only for dev with bad certs |
| `LOG_LEVEL` | No | `INFO` | Logging level |
| `KEEP_RAW_ATTACHMENTS` | No | `true` | Delete downloaded files after package if `false` |
| `KEEP_EXTRACTED_TXT` | No | `true` | Write `extracted/SRC_*.txt` per source |
| `RETENTION_DAYS` | No | `0` | Delete old ticket folders under `OUTPUT_DIR` (0 = off) |
| `RAGFLOW_WEBHOOK_URL` | No | — | Default webhook when `callback_url` omitted |
| `IMAGE_ANALYSIS_MODE` | No | `ocr` | `ocr` \| `vision` \| `ui` |
| `OPENAI_BASE_URL` | Vision | — | e.g. `https://api.openai.com` or local OpenAI-compatible server |
| `OPENAI_API_KEY` | Vision | — | API key |
| `OPENAI_MODEL` | Vision | — | e.g. `gpt-4o-mini` |
| `OPENAI_FORCE_JSON` | No | `true` | Request JSON response format when supported |
| `VISION_APPEND_TO_TEXT` | No | `true` | Append `[vision_output]` JSON into source `text` |
| `OPENAI_VISION_PROMPT` | No | (see example) | Single-line prompt for screenshot analysis |
| `TESSERACT_CMD` | No | auto on Windows | Full path to `tesseract` binary |

---

## Handoff guide for RAGFlow / downstream AI (Steps 4–5)

**Input file:** `output/<TICKET>/ticket_raw_package.json`

**Do not** use `attachments_manifest.json` as the primary agent input unless you need audit trails or file paths.

### Suggested RAGFlow agent responsibilities

| Agent / stage | Suggested focus |
|---------------|-----------------|
| Requirements | Functional/non-functional requirements from BRDs, description, comments |
| Decisions | Explicit decisions and approvals in comments |
| Approvals | Sign-offs, compliance, risk, PO, deployment gates |
| Risks / compliance | Regulatory PDFs, control-unit mentions, fraud notices |
| Gaps & conflicts | Contradictions between BRD versions, comments, and screenshots |
| Document writer | Merge structured facts into Word template using only cited sources |

### How to cite sources

Each fact in generated documents should trace to `source_id` (e.g. `SRC_016`) and optionally `attachment_id` from metadata.

### Image / wireframe sources

For `source_type: attachment` with `file_type: png|jpg|jpeg`:

- Read `metadata.vision.data.screens[]` for structured UI flows
- Read `metadata.vision_summary` for a short deterministic index
- Read `text` for OCR + optional `[vision_output]` duplicate

The `notes` arrays inside vision JSON are **model-generated structured notes**, not a separate summarization layer from this packager.

---

## Deduplication behavior

1. **By filename:** If the same filename appears multiple times on the ticket, only the attachment with the latest `created` timestamp is downloaded. Older ones are `skipped` with reason `superseded` in the manifest.
2. **By SHA256:** After download, files with identical content hash are skipped with reason `duplicate_hash`.

Same SHA256 means the file bytes are identical (duplicate upload), not merely the same name.

---

## Future plans / roadmap

### Near term (production readiness)

- [ ] **API authentication** (API key or JWT on `/package` and `/jobs`)
- [ ] **Persistent job store** (SQLite/Redis) so restarts do not lose `job_id`
- [ ] **Concurrency limits** and per-ticket timeouts
- [ ] **Max attachment size** guardrails
- [ ] **Download HTTP endpoint** for output files (optional)
- [ ] Fix/configure **RAGFLOW_WEBHOOK_URL** for real canvas/webhook IDs (placeholder returns 400 today)

### Extraction enhancements

- [ ] **Email nested attachments** → promote inner files to separate `sources[]`
- [ ] **UI pipeline** (`image_mode=ui`): deterministic screen/element detection (replace placeholder)
- [ ] Broader formats (`.xls`, `.pptx`, archives) as needed
- [ ] Scheduled **retention job** (cron) instead of only cleanup-on-run

### RAGFlow (out of repo)

- [ ] Step 4 multi-agent pipeline (requirements, decisions, approvals, risks, gaps)
- [ ] Step 5 template-based Word/PDF generation from merged context
- [ ] Human-in-the-loop review before publish

### Explicit non-goals (stay in RAGFlow)

- Final document styling and template logic
- Business summarization that invents facts not in sources
- Writing back to Jira (unless added as a separate future service)

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `JIRA_BASE_URL is required` | Missing `.env` or wrong cwd | Copy `.env.example` → `.env`; run from `jira_ticket_packager/` |
| `ImportError` on relative imports | Running wrong module path | Use `python main.py` from package folder, or `uvicorn api:app` with cwd = package folder |
| Image `text` empty, `unsupported` | `--no-ocr`, missing Tesseract, or missing Pillow | Install Tesseract; set `TESSERACT_CMD`; do not use `--no-ocr` |
| `attachments_manifest` inside package JSON | Old API process | Restart uvicorn/gunicorn after pulling latest code |
| Webhook `400 Canvas not found` | Placeholder `RAGFLOW_WEBHOOK_URL` | Set real RAGFlow webhook URL in `.env` or `callback_url` |
| Port 8000 already in use | Orphan uvicorn | Stop process on port 8000, restart server |
| Vision not in output | `IMAGE_ANALYSIS_MODE=ocr` | Set `vision` in env or pass `"image_mode": "vision"` to API |
| Large package JSON | `VISION_APPEND_TO_TEXT=true` | Set `VISION_APPEND_TO_TEXT=false` to keep vision only in `metadata` |

---

## Security notes

- Never commit `.env` (real API tokens, Jira passwords, OpenAI keys).
- Rotate any key that was ever committed to `.env.example` or chat logs.
- `ticket_raw_package.json` may contain confidential banking/regulatory content—treat `output/` as sensitive.
- `.gitignore` should exclude `output/` and `.env`.

---

## Quick reference for another AI continuing this project

**If you are an AI agent picking up this repo:**

1. Read this README and `.env.example`.
2. Implement **only** Steps 1–3 here unless explicitly asked to add Step 4–5 in-repo.
3. Primary output contract: `ticket_raw_package.json` shape above—keep it slim (no manifest inside).
4. Engineering details go to `attachments_manifest.json` only.
5. Downstream document generation belongs in **RAGFlow**, consuming `ticket_raw_package.json`.
6. After changing Python code, **restart** the API server before testing HTTP behavior.
7. Test with: `python main.py --ticket <KEY>` then inspect `output/<KEY>/`.
8. For vision screenshots: API `image_mode: "vision"` + valid `OPENAI_*` env vars.

**Repository layout:** monorepo folder `connect to jira/jira_ticket_packager/` is the deployable unit; parent folder may contain unrelated files.

---

## License / ownership

Internal enterprise project. Adjust license and ownership metadata as required by your organization.
