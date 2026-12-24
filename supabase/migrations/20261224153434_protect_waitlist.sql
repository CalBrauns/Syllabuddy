-- Signups now go through the join-waitlist Edge Function, which checks for bots.
-- The public can no longer write to the table directly.

drop policy "Anyone can join" on waitlist;
revoke all on waitlist from anon, authenticated;

-- Recent signups per visitor. ip_hash is a keyed hash, never the address itself.
create table waitlist_attempts (
    ip_hash    text not null,
    created_at timestamptz not null default now()
);
create index on waitlist_attempts (ip_hash, created_at);
alter table waitlist_attempts enable row level security;
revoke all on waitlist_attempts from anon, authenticated;

-- Adds an email, or returns false when this visitor has signed up too many
-- times. The limit is loose because a whole campus can share one address.
create function join_waitlist(p_email text, p_source text, p_ip_hash text) returns boolean
language plpgsql security invoker set search_path = public, pg_temp as $$
begin
    delete from waitlist_attempts where created_at < now() - interval '1 day';
    if (select count(*) from waitlist_attempts
        where ip_hash = p_ip_hash and created_at > now() - interval '1 hour') >= 30 then
        return false;
    end if;
    insert into waitlist_attempts (ip_hash) values (p_ip_hash);
    insert into waitlist (email, source) values (p_email, p_source) on conflict (email) do nothing;
    return true;
end $$;

revoke execute on function join_waitlist(text, text, text) from public, anon, authenticated;
grant execute on function join_waitlist(text, text, text) to service_role;
grant select, insert, delete on waitlist, waitlist_attempts to service_role;
