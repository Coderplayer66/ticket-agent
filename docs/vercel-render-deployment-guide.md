# Vercel + Render Deployment Guide

This guide is written for the current project structure:

- frontend: `web/`
- backend: `api/`
- queue / ingestion dependency: Redis

## 1. Deploy the backend first

Use Render, Railway, or a similar Python hosting provider. Render is a simple default for FastAPI.

### Create the backend service

1. Push this repository to GitHub.
2. In Render, create a new `Web Service`.
3. Connect the repository.
4. Set the root directory to `api`.
5. Use a Python runtime.

### Backend start command

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

### Backend environment variables

Set these in the Render dashboard:

```env
MAILTRAP_API_TOKEN=...
MAILTRAP_ACCOUNT_ID=...
MAILTRAP_INBOX_ID=...
MAILTRAP_BASE_URL=https://mailtrap.io
LLM_API_KEY=...
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
LLM_ENABLED=true
LLM_MODE=shadow
REDIS_URL=redis://...
TOKEN_ENCRYPTION_KEY=...
CORS_ALLOW_ORIGINS=https://www.your-domain.com
```

### Backend verification

After deploy, open:

```text
https://your-backend-domain.com/health
```

Expected result:

```json
{"status":"ok"}
```

## 2. Provision Redis

This project expects Redis for queue-backed flows.

Recommended options:

- Render Key Value
- Railway Redis
- Upstash Redis

Once created, copy the Redis connection string into `REDIS_URL` on the backend.

## 3. Deploy the frontend to Vercel

### Create the frontend project

1. In Vercel, create a new project from the same repository.
2. Set the root directory to `web`.
3. Keep the framework as Next.js.

### Frontend environment variables

```env
NEXT_PUBLIC_API_URL=https://your-backend-domain.com
NEXT_PUBLIC_SITE_URL=https://www.your-domain.com
```

### Frontend verification

After deploy, verify these URLs:

```text
https://your-frontend-domain.com/
https://your-frontend-domain.com/overview
https://your-frontend-domain.com/robots.txt
https://your-frontend-domain.com/sitemap.xml
```

## 4. Bind the custom domain

Recommended split:

- frontend: `www.your-domain.com`
- backend: `api.your-domain.com`

Then update:

### Frontend

```env
NEXT_PUBLIC_API_URL=https://api.your-domain.com
NEXT_PUBLIC_SITE_URL=https://www.your-domain.com
```

### Backend

```env
CORS_ALLOW_ORIGINS=https://www.your-domain.com
```

## 5. Run the first live workflow

After both services are online:

1. Open `https://www.your-domain.com/settings`
2. Click `Test Mailtrap connection`
3. Click `Sync Mailtrap inbox`
4. Open a synced complaint case
5. Confirm analyze output appears
6. Confirm KB / RAG references are present
7. Confirm a reply draft is generated

## 6. Make it searchable

Once the site is live:

1. Open [Google Search Console](https://search.google.com/search-console/about)
2. Add the property for `https://www.your-domain.com`
3. Submit:

```text
https://www.your-domain.com/sitemap.xml
```

4. Request indexing for:
   - `/overview`
   - `/`

## 7. Common mistakes

- Leaving `NEXT_PUBLIC_API_URL` pointed at localhost
- Forgetting to update `CORS_ALLOW_ORIGINS`
- Deploying the frontend before the backend is reachable
- Not provisioning Redis
- Launching before Mailtrap test and sync have been verified

## 8. Recommended launch order

1. Redis
2. Backend
3. Frontend
4. Custom domains
5. Mailtrap test
6. First end-to-end complaint workflow
7. Search Console submission
