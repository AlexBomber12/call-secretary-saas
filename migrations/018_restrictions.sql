-- Only restrictive operations. Entries contain no phone, transcript, token or URL.
create table pending_restrictions (
 id uuid primary key default gen_random_uuid(),
 action text not null check (action in ('disable','disconnect','revoke','ai_revoke')),
 target uuid not null,
 created timestamptz not null default clock_timestamp()
);
-- PostgreSQL requires update privilege on one column for SELECT FOR UPDATE.
grant update(created) on pending_restrictions to cs_api;
grant select,insert,delete on pending_restrictions to cs_api;
