# Ticket Agent

AI-powered support operations workflow for complaint emails, with routing, drafting, execution, and auditability built in.

![License: MIT](https://img.shields.io/badge/license-MIT-black)
![Backend: FastAPI](https://img.shields.io/badge/backend-FastAPI-05998b)
![Frontend: Next.js](https://img.shields.io/badge/frontend-Next.js-111111)
![LLM Workflow](https://img.shields.io/badge/AI-agentic%20workflow-2563eb)

This repository is a practical demo of how to build an AI support agent that is:
- stateful instead of prompt-only
- auditable instead of opaque
- safety-aware instead of auto-send-by-default
- measurable instead of "looks good in the UI"

It turns inbound support emails into a structured case flow:

- ingest email from Mailtrap
- extract issue fields with rules + LLM
- route the case into `auto_execute`, `approval`, or `block`
- generate a customer reply draft
- execute outbound actions through adapters
- persist the full trail for audit and replay

The backend stores cases, review status, and case events in SQLite; the LLM handles extraction, priority scoring, and reply drafting.

![Ticket Agent UI](docs/github/inbox-case-workspace.png)

Operator UI snapshot showing the inbox workspace with live case handling controls.

## What It Does

- Complaint intake from Mailtrap Sandbox
- Structured extraction for issue type, severity, account and evidence fields
- Rule engine plus LLM-assisted decisioning
- AI-generated support reply drafting and revision
- Human-in-the-loop approval for risky or incomplete cases
- Adapter-based execution for notifications and customer replies
- SQLite-backed case state and audit log
- Offline evaluation with release gates
- Next.js operator UI for inbox, case workspace, and settings

## Product Flow

```text
Mailtrap / email input
  -> analyze
  -> extract structured fields
  -> decide path
  -> generate reply draft
  -> human review or auto execution
  -> outbound adapter
  -> audit log + persisted case state
```

## Tech Stack

- Backend: FastAPI, Python
- Frontend: Next.js, TypeScript, Tailwind CSS
- Storage: SQLite
- Queue: Redis
- LLM: OpenAI-compatible endpoint, defaulting to DeepSeek-compatible config
- Email intake: Mailtrap Sandbox API
- Outbound reply: mock adapter or SMTP / Mailtrap SMTP

## Repository Structure

```text
api/        FastAPI routes and orchestration logic
core/       adapters, extraction, state, storage, ingestion
web/        Next.js operator UI
eval/       offline evaluation, release gate, report generation
tests/      regression tests
docs/       product and deployment documentation
policies/   reply and workflow policy config
data/       local runtime state and SQLite database
```

## Run

### 1. Clone the repo

```bash
git clone https://github.com/Coderplayer66/ticket-agent.git
cd ticket-agent
```

### 2. Configure environment variables

Copy the template and fill in the values you actually need:

```bash
cp .env.example .env
```

At minimum, local development usually needs:

- `LLM_API_KEY`
- `LLM_ENABLED`
- `NEXT_PUBLIC_API_URL`
- `CORS_ALLOW_ORIGINS`

If you want inbound Mailtrap sync:

- `MAILTRAP_API_TOKEN`
- `MAILTRAP_ACCOUNT_ID`
- `MAILTRAP_INBOX_ID`

If you want real outbound email delivery:

- `SMTP_*` or `MAILTRAP_SMTP_*`

### 3. Install Python dependencies and start the backend

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd api
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

### 4. Start the frontend

Open a second terminal:

```bash
cd web
npm install
npm run dev
```

Then open:

- Frontend: [http://localhost:3000](http://localhost:3000)
- Backend health: [http://localhost:8000/health](http://localhost:8000/health)

## Running the Demo

### Inbox flow

1. Sync Mailtrap inbox from the settings page or API
2. Open a case in the inbox UI
3. Review extracted fields and routing decision
4. Regenerate or edit the reply draft
5. Save draft or send reply through the configured adapter

### Useful endpoints

- `GET /health`
- `GET /runs`
- `GET /runs/{run_id}`
- `POST /analyze`
- `POST /mailtrap/sync`
- `GET /mailtrap/status`
- `GET /smtp/status`
- `POST /smtp/test`

## Mailtrap Integration

### Inbound

Mailtrap Sandbox is used as the source inbox for complaint emails.

Required variables:

```env
MAILTRAP_API_TOKEN=...
MAILTRAP_ACCOUNT_ID=...
MAILTRAP_INBOX_ID=...
MAILTRAP_BASE_URL=https://mailtrap.io
```

### Outbound

The project supports real SMTP-based reply delivery.

You can configure either standard SMTP variables:

```env
SMTP_HOST=...
SMTP_PORT=587
SMTP_USER=...
SMTP_PASSWORD=...
SMTP_FROM_EMAIL=...
SMTP_USE_TLS=true
```

Or Mailtrap SMTP aliases:

```env
MAILTRAP_SMTP_HOST=...
MAILTRAP_SMTP_PORT=587
MAILTRAP_SMTP_USER=...
MAILTRAP_SMTP_PASSWORD=...
MAILTRAP_SMTP_FROM_EMAIL=...
MAILTRAP_SMTP_USE_TLS=true
```

Important:

- `reply_adapter=smtp_reply` is now blocked unless SMTP is actually configured
- the settings page can test SMTP connectivity before you enable it
- outbound replies fall back to the case sender when no extracted customer email is available

## Evaluation and Release Gate

The repo includes an offline evaluation pipeline and a hard release gate.

Run:

```bash
python3 eval/run_eval.py
python3 eval/report.py
```

Default thresholds:

- overall pass rate `>= 85%`
- `issue_type` accuracy `>= 85%`
- `severity` accuracy `>= 90%`
- `path` accuracy `>= 90%`

If the gate fails, the script exits non-zero so it can block CI or deployment.

## GitHub Actions

The repository includes a CI workflow:

```text
.github/workflows/eval-gate.yml
```

It runs on `push` and `pull_request` and covers:

- evaluation gate tests
- `eval/run_eval.py`
- `eval/report.py`
- artifact upload for eval output and reports

## Safety Model

This project does not assume the LLM is always right.

Key safety patterns in the codebase:

- sensitive PII (cards, phone numbers, national IDs, bearer tokens/keys) is redacted before external LLM extraction and reply drafting (`core/privacy/pii_redactor.py`)
- rules remain first-class for routing
- risky cases are routed to human review
- reply generation uses explicit bilingual (ZH/EN) policy constraints (`policies/reply_policy.yaml`)
- execution goes through adapters instead of inline side effects
- case state and events are persisted for auditability

## Current Limitations

- Real production email auth, threading, and delivery handling are still demo-grade
- Some extraction quality still depends on prompt and test coverage
- SMTP delivery requires real credentials; the repo does not ship usable defaults
- The project is built for local/demo deployment, not hardened multi-tenant production

## Screens and Docs

Useful docs in this repo:

- `docs/product-functional-architecture.md`
- `docs/deployment-readiness-plan.md`
- `docs/vercel-render-deployment-guide.md`
- `docs/failure-boundary.md`

## Why This Repo Exists

This project is meant to show how to build an AI agent workflow that is:

- case state and review workflow around the model calls
- inspectable, not opaque
- testable, not vibes-based
- adaptable to real support operations

## License

MIT. See [LICENSE](LICENSE).
