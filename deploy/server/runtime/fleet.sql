-- Run after assigned.sql. The gateway pin is permanent, the receiving tenancy is not.
\if :{?managed_install}
\else
begin;
\endif
set local lock_timeout='4s';
lock table carrier_routes,lines,assignments in share row exclusive mode;
do $$ begin
 if exists(select from carrier_routes where enabled or status<>'off' or applied<>revision)
 then raise exception 'withdraw named registrations before upgrade'; end if;
end $$;
alter table carrier_routes add column if not exists recipient uuid references assignments(id),
 add column if not exists profile jsonb;
create table if not exists carrier_history(
 pin uuid not null references carrier_routes, version bigint not null,
 profile jsonb, recipient uuid references assignments, operation text not null,
 actor uuid, recorded timestamptz not null default now(), primary key(pin,version));
update carrier_routes c set recipient=c.pin where
 not exists(select from carrier_history h where h.pin=c.pin)
 and exists(select from assignments a where a.id=c.pin and a.ended is null);
insert into carrier_history(pin,version,profile,recipient,operation)
 select pin,revision,profile,recipient,'bootstrap' from carrier_routes c
 where not exists(select from carrier_history h where h.pin=c.pin);
grant select,insert on carrier_history to cs_api;
create table if not exists retired_accounts(
 kind text not null check(kind in ('sip','openai')), handle text not null check(handle<>'default'),
 actor uuid not null, recorded timestamptz not null default now(), primary key(kind,handle));
grant select,insert on retired_accounts to cs_api;
grant update(recipient,profile) on carrier_routes to cs_api;
alter table pilot_reports add column if not exists profile jsonb;
grant select(profile,id) on pilot_reports to cs_voice;
create or replace view named_ready as
 select id from incoming_ready
 union all
 select a.id from assignments a join lines l on l.id=a.line and a.ver=l.ver
 join accounts u on u.ws=a.ws
 where a.ended is null and not a.pooled and l.state='pending' and not u.disabled;
grant select on named_ready to cs_api;
do $views$
declare r record; login text;
begin
 for r in select pin,carrier from carrier_routes loop
   login := 'gate_'||replace(r.pin::text,'-','');
   execute format('create or replace view %I.incoming_ready with (security_barrier=true) as
     select c.pin as id from public.carrier_routes c
     join public.named_ready a on a.id=c.recipient
     join public.assignments current_a on current_a.id=a.id
     join public.assignments original on original.id=c.pin and original.line=current_a.line
     where c.pin=%L and c.carrier=%L',login,r.pin,r.carrier);
   execute format('create or replace view %I.carrier_account with (security_barrier=true) as
     select revision,coalesce(profile->>''sip'',''default'') as handle
     from public.carrier_routes where pin=%L and carrier=%L and enabled',login,r.pin,r.carrier);
   execute format('grant select on %I.carrier_account to %I',login,login);
 end loop;
end $views$;
\if :{?managed_install}
\else
commit;
\endif
