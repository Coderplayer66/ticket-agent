# Ticket Agent web frontend

Next.js frontend for the ticket agent in the repository root. It talks to the FastAPI backend (`api/main.py`) and provides the ticket submission form, the case list and detail views, and the review queue.

## Run locally

Start the backend from the repository root first (see the root README), then:

```bash
npm install
npm run dev
```

Open http://localhost:3000. The frontend expects the backend at the URL configured in `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

## Checks

```bash
npm run lint
npm run build
```
