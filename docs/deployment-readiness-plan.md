# Deployment Readiness Plan

## 1. Core Services

- Frontend: Next.js app in `web/`
- Backend: FastAPI app in `api/`
- Queue: Redis for async ingestion / worker flow
- Mail intake: Mailtrap Sandbox API
- LLM: DeepSeek-compatible OpenAI API

## 2. Required Environment Variables

### Backend

- `MAILTRAP_API_TOKEN`
- `MAILTRAP_ACCOUNT_ID`
- `MAILTRAP_INBOX_ID`
- `MAILTRAP_BASE_URL`
- `LLM_API_KEY`
- `LLM_BASE_URL`
- `LLM_MODEL`
- `LLM_ENABLED`
- `REDIS_URL`
- `TOKEN_ENCRYPTION_KEY`
- `CORS_ALLOW_ORIGINS`

### Frontend

- `NEXT_PUBLIC_API_URL`

## 3. Pre-Launch Checks

1. Start Redis and confirm `REDIS_URL` is reachable.
2. Start FastAPI and verify `/health` returns `{"status":"ok"}`.
3. Confirm `POST /mailtrap/test` succeeds.
4. Confirm `POST /mailtrap/sync` can fetch at least one sample message.
5. Run one full analyze flow from the web app.
6. Validate Settings, Inbox, Dashboard, and Analyze page all point to the deployed backend domain.

## 4. Recommended Release Sequence

1. Deploy Redis.
2. Deploy FastAPI with backend env vars.
3. Set `CORS_ALLOW_ORIGINS` to the real frontend domain.
4. Deploy Next.js with `NEXT_PUBLIC_API_URL` pointed at the backend domain.
5. Run Mailtrap connection test from Settings.
6. Run one sync and verify a complaint email reaches the analyze flow.
7. Verify reply draft generation and manual send flow.

## 5. Current Risks

- Mailtrap API path has been integrated structurally, but still needs one live production-style verification in your environment.
- If Redis is unavailable, ingestion and queue-backed flows will degrade or fail.
- If `NEXT_PUBLIC_API_URL` or `CORS_ALLOW_ORIGINS` are left as localhost values, the deployed app will appear broken even though the code is healthy.

## 6. Go-Live Recommendation

The project is ready for a staged online release after one final live validation round:

- Mailtrap connection test
- Mailtrap sync
- analyze -> RAG -> reply draft
- manual send / execution flow

Use a staging domain first, then promote to production after the first successful end-to-end run.
