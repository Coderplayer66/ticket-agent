# Contributing

Thanks for contributing to Ticket Agent.

## Development Setup

### Backend

```bash
cd api
source .venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Frontend

```bash
cd web
npm install
npm run dev
```

## Before Opening a PR

- make sure the app still runs locally
- run frontend lint:

```bash
cd web
npm run lint
```

- run evaluation gate:

```bash
python3 eval/run_eval.py
python3 eval/report.py
```

- avoid committing local runtime files, secrets, or generated artifacts

## Project Conventions

- keep routing and workflow behavior explicit and auditable
- prefer safe fallbacks over silent failure
- treat risky customer-facing actions as human-review-first
- do not hardcode secrets or real credentials
- keep UI changes aligned with the existing product language

## Pull Request Guidance

Good PRs in this repo usually include:

- what changed
- why it changed
- how it was verified
- any risk, limitation, or follow-up work

## Scope

This repository is a demo system, but contributions should still preserve:

- traceability
- safety checks
- evaluation visibility
- operator usability
