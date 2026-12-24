-- Syllabuddy schema.
--
-- user_id is the Clerk user id. The backend connects as the database owner and
-- checks ownership itself. Row level security is on with no policies, so
-- Supabase's public API can't read or write any of these tables.

create table classes (
    id      bigint generated always as identity primary key,
    user_id text not null,
    name    text not null,
    color   text not null default '#6366f1'
);
create index on classes (user_id);

create table tasks (
    id              bigint generated always as identity primary key,
    class_id        bigint not null references classes (id) on delete cascade,
    title           text not null,
    type            text not null check (type in ('exam', 'assignment', 'project', 'reading', 'quiz', 'other')),
    due_date        date not null,
    description     text not null default '',
    estimated_hours double precision not null default 1 check (estimated_hours > 0),
    hidden          boolean not null default false,
    topics          jsonb not null default '[]'
);
create index on tasks (class_id);

-- Sessions the student finished or moved. Planned ones are worked out on the fly.
create table study_sessions (
    id        bigint generated always as identity primary key,
    task_id   bigint not null references tasks (id) on delete cascade,
    date      date not null,
    start_min integer not null check (start_min >= 0 and start_min < 1440),
    hours     double precision not null check (hours > 0),
    done      boolean not null default false,
    focus     text not null default '',
    topics    jsonb not null default '[]'
);
create index on study_sessions (task_id);

create table session_skips (
    task_id bigint not null references tasks (id) on delete cascade,
    date    date not null,
    primary key (task_id, date)
);

create table busy_times (
    id        bigint generated always as identity primary key,
    user_id   text not null,
    label     text not null default '',
    days      jsonb not null,  -- 0 = Monday … 6 = Sunday
    start_min integer not null,
    end_min   integer not null
);
create index on busy_times (user_id);

create table vacations (
    id         bigint generated always as identity primary key,
    user_id    text not null,
    label      text not null default '',
    start_date date not null,
    end_date   date not null
);
create index on vacations (user_id);

create table settings (
    user_id text not null,
    key     text not null,
    value   text not null,
    primary key (user_id, key)
);

alter table classes        enable row level security;
alter table tasks          enable row level security;
alter table study_sessions enable row level security;
alter table session_skips  enable row level security;
alter table busy_times     enable row level security;
alter table vacations      enable row level security;
alter table settings       enable row level security;
