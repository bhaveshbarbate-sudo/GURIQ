# GURIQ

GURIQ is an AI-powered life navigation platform that generates personalized three-month roadmaps from onboarding answers.

## Project structure

- `guriq-frontend/` — Next.js + Tailwind frontend
- `backend/` — FastAPI backend with LiteLLM and optional Supabase persistence
- `docker-compose.yml` — local full-stack orchestration
- `.github/workflows/ci.yml` — CI pipeline for frontend build and backend validation

## Local setup

### Frontend

```bash
cd guriq-frontend
npm install
npm run dev
```

Create `guriq-frontend/.env.local` with:

```env
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-anon-key
```

### Backend

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
set LITELLM_MODEL=qwen2.5
```

Optional Supabase persistence:

```bash
set SUPABASE_URL=https://your-project.supabase.co
set SUPABASE_SERVICE_KEY=your-service-key
```

Run the backend:

```bash
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Docker Compose

From the repository root, you can launch the full stack together:

```bash
docker-compose up --build
```

This starts:
- frontend on `http://localhost:3000`
- backend on `http://localhost:8000`

## Deployment

### Vercel

- Deploy the frontend from `guriq-frontend/`.
- Set `NEXT_PUBLIC_BACKEND_URL` to the backend deployment URL.
- Vercel will detect the Next.js app and run `npm run build`.

### Railway

- Deploy the backend from `backend/`.
- Railway can build using `backend/Dockerfile`.
- Set `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, and `LITELLM_MODEL` in Railway environment variables.
- Railway should run: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.

## Final running model

- `LiteLLM` with local `qwen2.5`

## Additional files

- `backend/Dockerfile` — containerizes the API
- `backend/railway.json` — Railway build/start config
- `guriq-frontend/Dockerfile` — frontend container image
- `guriq-frontend/vercel.json` — Vercel configuration for the frontend
- `.github/workflows/ci.yml` — CI pipeline for build and Python validation
