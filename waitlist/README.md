# Waitlist page

One static page. Signups go through the `join-waitlist` Edge Function to the `waitlist` table in Supabase, where you can see them under **Table Editor**.

## Put it online with Vercel

1. In Vercel, add a new project and import this repo.
2. Set **Root Directory** to `waitlist` and **Framework Preset** to Other. Leave the build settings empty.
3. If this branch isn't merged into `main` yet, set it as the production branch.

## See where signups come from

Add `?from=` to the links you share, for example `?from=tiktok` or `?from=flyer`. It's saved in the `source` column.

## Stopping spam

A hidden field catches simple bots, and each network can sign up 30 times an hour. To add Cloudflare's bot check:

1. In Cloudflare, open **Turnstile** and add a widget for your domain.
2. Paste its **site key** into `TURNSTILE_SITE_KEY` in `index.html`, and deploy the page.
3. In Supabase, open **Edge Functions**, then **Secrets**, and save the **secret key** as `TURNSTILE_SECRET_KEY`.

Do step 3 last. Signups need the check as soon as the secret is saved.
