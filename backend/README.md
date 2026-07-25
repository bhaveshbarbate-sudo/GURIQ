# GURIQ Backend

This backend runs a FastAPI service that generates a personalized roadmap using LiteLLM and a local Qwen2.5 model, then persists onboarding responses to Supabase.

## Setup

1. Create a Python virtual environment:

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Set required environment variables:

```bash
set SUPABASE_URL=https://your-project.supabase.co
set SUPABASE_SERVICE_KEY=your-service-key
set LITELLM_MODEL=qwen2.5
```

4. Run the API:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Database schema

Create a table named `onboarding_responses` with at least these columns:

- `id` bigint (primary key)
- `name` text
- `focus_area` text
- `timeline` text
- `challenge` text
- `priority` text
- `roadmap` text
- `created_at` timestamp with time zone default now()

## Endpoints

- `GET /` - health check
- `POST /roadmap` - generate roadmap and persist onboarding data
