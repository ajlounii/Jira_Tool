# Jira Ticket Packager (ETL)

Fetch a Jira ticket, download/dedupe attachments, extract raw text, and build an AI-ready **raw package** (no LLM, no summarization).

## What it produces

For a ticket key like `BT-86777`, it creates:

```
output/
  BT-86777/
    raw/
      attachments/
    extracted/
    ticket_raw_package.json
    attachments_manifest.json
    extraction_report.json
```

The main output is `ticket_raw_package.json`.

## Setup

- Copy `.env.example` to `.env` and set Jira credentials.
- Install dependencies from `requirements.txt`.

## Run

From the `jira_ticket_packager/` folder:

```bash
python main.py --ticket BT-86777
```

Optional flags:

- `--output-dir output`
- `--log-level INFO`
- `--no-ocr` (skip OCR even if installed)

## Notes

- This project implements **Steps 1–3 (ETL)** only.\n- Steps 4–5 (analysis / RAGFlow agents) are intentionally not implemented; `agents/` is a placeholder package.
