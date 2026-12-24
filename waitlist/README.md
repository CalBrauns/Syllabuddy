# Waitlist page

One static page. Signups go to the `waitlist` table in Supabase, where you can see them under **Table Editor**.

## Put it online with Vercel

1. In Vercel, add a new project and import this repo.
2. Set **Root Directory** to `waitlist` and **Framework Preset** to Other. Leave the build settings empty.
3. If this branch isn't merged into `main` yet, set it as the production branch.

## See where signups come from

Add `?from=` to the links you share, for example `?from=tiktok` or `?from=flyer`. It's saved in the `source` column.
