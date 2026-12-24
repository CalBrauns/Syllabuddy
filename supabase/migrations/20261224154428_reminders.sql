-- Daily study emails. Only addresses Clerk has verified are stored here.

create table reminders (
    user_id           text primary key,
    email             text not null,
    timezone          text not null,
    hour              integer not null check (hour between 0 and 23),
    unsubscribe_token uuid not null unique default gen_random_uuid(),
    last_sent         date
);

alter table reminders enable row level security;
revoke all on reminders from anon, authenticated;
