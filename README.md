# Syllabuddy

Turns a syllabus into a study plan: what to study, and when.

- `backend/`: FastAPI, planner, Claude syllabus reader
- `frontend/`: React and Vite
- `supabase/migrations/`: database schema

## Connect to Supabase

The Syllabuddy project already exists and has the schema in `supabase/migrations`.

1. In Supabase, open **Project Settings**, then **Database**, and reset the database password. Save it in a password manager.
2. Click **Connect**, choose **Session pooler**, and copy the connection string. Put your password in it.
3. Set it as `DATABASE_URL` wherever the backend runs. Never put it in the frontend or commit it.

For a separate project, run the files in `supabase/migrations` in its SQL Editor, in order.

## Environment variables

Backend:

| Name | What it is |
|---|---|
| `DATABASE_URL` | Supabase connection string |
| `ANTHROPIC_API_KEY` | Claude API key |
| `CLERK_JWKS_URL` | Clerk's JWKS address |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_ID` | Stripe |
| `FRONTEND_URL`, `ALLOWED_ORIGINS` | Where the frontend is hosted |

Frontend: `VITE_CLERK_PUBLISHABLE_KEY` and `VITE_API_URL` (the backend's address).

## Run it locally

    cd backend && pip install -r requirements.txt && uvicorn main:app --reload
    cd frontend && npm install && npm run dev

## Tests

    cd backend && pip install pytest && TEST_DATABASE_URL=postgresql://... pytest

The API tests use a temporary schema and delete it afterward. Without `TEST_DATABASE_URL`, only the planner tests run.
