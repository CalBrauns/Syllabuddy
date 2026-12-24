-- Launch waitlist. The public page can add a row and nothing else: no reading,
-- changing or deleting, and it can only set these two columns.

create table waitlist (
    id         bigint generated always as identity primary key,
    email      text not null unique
               check (length(email) <= 254 and email = lower(email) and email ~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$'),
    source     text not null default '' check (length(source) <= 40),
    created_at timestamptz not null default now()
);

alter table waitlist enable row level security;
revoke all on waitlist from anon, authenticated;
grant insert (email, source) on waitlist to anon;

create policy "Anyone can join" on waitlist for insert to anon with check (true);
