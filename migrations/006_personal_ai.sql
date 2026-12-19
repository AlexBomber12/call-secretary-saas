-- Pre-scope authentication index. No message bodies or caller identifiers here.
create table ai_grants(
 ws uuid primary key references accounts(ws), digest text unique not null,
 generation uuid not null default gen_random_uuid(), expires timestamptz not null,
 unique(ws,generation)
);
create table outbound_tasks(
 ws uuid references accounts(ws), id uuid default gen_random_uuid(), created timestamptz not null default now(),
 dedupe uuid not null, original text not null, title text not null check(length(title) between 1 and 500),
 version int not null default 1, state text not null default 'draft' check(state in ('draft','cancelled')),
 primary key(ws,id),unique(ws,dedupe)
);
alter table outbound_tasks enable row level security;
alter table outbound_tasks force row level security;
create policy own on outbound_tasks using (ws=nullif(current_setting('app.ws',true),'')::uuid)
 with check (ws=nullif(current_setting('app.ws',true),'')::uuid);
grant select,insert,delete,update(title,state,version) on outbound_tasks to cs_api;

-- Offline, fixed destination. Grant deletion cascades through pending deliveries.
create table ai_subscriptions(
 ws uuid primary key, generation uuid not null, sid text unique not null,
 expires timestamptz not null, unique(ws,sid),
 foreign key(ws,generation) references ai_grants(ws,generation) on delete cascade
);
create table ai_events(
 id uuid primary key default gen_random_uuid(), ws uuid not null, sid text not null,
 kind text check(kind in ('message','task')), item uuid not null, version integer not null,
 created timestamptz not null default now(), due timestamptz not null default now(),
 attempts integer not null default 0,
 foreign key(ws,sid) references ai_subscriptions(ws,sid) on delete cascade
);
grant select,insert,delete,update(expires) on ai_grants to cs_api;
grant select,insert,delete,update(expires) on ai_subscriptions to cs_api;
grant select,insert,delete,update(attempts,due) on ai_events to cs_api;
create index ai_event_due on ai_events(due) where attempts<4;
create function queue_ai_event() returns trigger language plpgsql
 set search_path=pg_catalog,public,pg_temp as $$
begin
 insert into public.ai_events(ws,sid,kind,item,version)
 select s.ws,s.sid,tg_argv[0],new.id,coalesce((to_jsonb(new)->>'version')::integer,1)
 from public.ai_subscriptions s where s.ws=new.ws and s.expires>now() for key share of s;
 return new;
end$$;
revoke all on function queue_ai_event() from public;
create trigger ai_task after insert or update on outbound_tasks for each row execute function queue_ai_event('task');
create trigger ai_message after update of summary on calls for each row
 when(new.summary is not null and old.summary is distinct from new.summary)
 execute function queue_ai_event('message');
