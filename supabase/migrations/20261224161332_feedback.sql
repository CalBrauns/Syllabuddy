-- Notes students send from inside the app. Read them in Supabase's Table Editor.

create table feedback (
    id         bigint generated always as identity primary key,
    user_id    text not null,
    message    text not null check (length(message) between 1 and 4000),
    screen     text not null default '',
    created_at timestamptz not null default now()
);
create index on feedback (user_id, created_at);

alter table feedback enable row level security;
revoke all on feedback from anon, authenticated;
