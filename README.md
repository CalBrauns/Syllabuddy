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
| `CLERK_SECRET_KEY` | Clerk's secret key. Needed for account deletion and reminders |
| `FRONTEND_URL`, `ALLOWED_ORIGINS` | Where the frontend is hosted, with no slash at the end |
| `API_URL` | The backend's own public address, for unsubscribe links |
| `RESEND_API_KEY`, `REMINDER_FROM` | Resend key, and a sender like `Syllabuddy <hello@yourdomain.com>` |
| `BETA_MODE` | Set to `true` while testing: unlimited classes, no upgrade button, no charges |
| `ALL_UPLOADS_PER_DAY` | Optional. Most syllabi read per day across all users, to cap the Claude bill. Default 200. |
| `CRON_SECRET` | A long random password for the reminder schedule |

Frontend: `VITE_CLERK_PUBLISHABLE_KEY` and `VITE_API_URL` (the backend's address).

## Daily emails

Once the reminder settings above are in place, have your host or a scheduler call this every 15 minutes:

    curl -X POST -H "Authorization: Bearer $CRON_SECRET" $API_URL/reminders/run

Each student gets at most one a day, at the hour they picked, and only when there's something to do.

## Beta testing

Set `BETA_MODE` to `true`. Only the database, Claude and Clerk settings, `FRONTEND_URL` and `ALLOWED_ORIGINS` are needed; Stripe and Resend can wait. Feedback lands in the `feedback` table in Supabase. To choose who can join, turn on the allowlist in Clerk.

## Before launch

- Remove `BETA_MODE`. Students with more than one class keep them, but can't add more without upgrading.

- In Clerk, turn off "Allow users to delete their accounts". Deleting from Syllabuddy also removes their data and cancels billing; Clerk's own button wouldn't.
- In Stripe, turn on the customer portal so students can cancel.

## Test it on your own computer

On Windows, double-click **Start Syllabuddy.bat**. Anywhere else, run `python dev.py`.

You need Python 3.10+, Node 20+, and a Claude API key in `backend/.env` (never commit that file):

    ANTHROPIC_API_KEY=sk-ant-...

It installs what it needs, then opens the app with no login and unlimited classes. It uses its own database in the `.dev` folder, not Supabase. Delete `.dev` to start fresh.

## Tests

    cd backend && pip install pytest && TEST_DATABASE_URL=postgresql://... pytest

The API tests use a temporary schema and delete it afterward. Without `TEST_DATABASE_URL`, only the planner tests run.
