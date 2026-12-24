-- Existing offers still include a dedicated line and keep their original claim path.
alter table invites add outbound_only boolean not null default false
 check(not outbound_only or internal);
alter table internal_subscriptions add line_optional boolean not null default false;
create or replace function claim(t text,i text,s text,e text) returns uuid language plpgsql security definer
 set search_path=pg_catalog,public,pg_temp as $$
declare w uuid; u uuid; offer public.invites%rowtype;
begin
 select * into offer from public.invites where token=t and email=e and expires>clock_timestamp() and not used for update;
 if not found then return null; end if;
 if offer.outbound_only then
   w := gen_random_uuid();
   insert into public.accounts(issuer,sub,email,ws) values(i,s,e,w) on conflict(issuer,sub) do update set ws=w
    where accounts.ws is null and accounts.admin and not accounts.disabled returning id into u;
   if u is null then return null; end if;
   perform set_config('app.ws',w::text,true);
   insert into public.assistants(ws) values(w);
   update public.invites set used=true where token=t;
   insert into public.audit(actor,action,target) values(u,'claim',w);
 else
   w := public.claim_base(t,i,s,e);
 end if;
 if w is not null and offer.internal then
   insert into public.internal_subscriptions(ws,invitation,line_optional) values(w,offer.id,offer.outbound_only);
 end if;
 return w;
end$$;

alter table lines drop constraint lines_state_check;
alter table lines add constraint lines_state_check check(state in
 ('available','pending','active','suspended','quarantine','retired','maintenance','outbound'));
alter table assignments add pooled boolean not null default false;

-- View uses the caller's row policies. A disconnected legacy account has no new rights.
create view optional_coverage with (security_invoker=true) as
 select ws from internal_subscriptions where line_optional and ended is null;
grant select on optional_coverage to cs_api;

-- Leases inherit both partial unique indexes. Only definite, closed attempts release
-- their identity. A lost handoff or a blocked provider session stays fenced.
create function release_pool() returns trigger language plpgsql
 set search_path=pg_catalog,public,pg_temp as $$
begin
 update public.assignments a set ended=clock_timestamp()
 where a.id=new.assignment and a.ws=new.ws and a.ver=new.line_version and a.pooled and a.ended is null
 and (
   (new.state in ('completed','partial','removed') and
     exists(select from public.slots s where s.ws=a.ws and s.id=new.attempt and s.state='closed'))
   -- Reconciliation holds the same workspace lock as preflight. Without a
   -- durable slot, submit could never have handed this attempt to the PBX.
   or (new.state='unknown' and new.deadline<clock_timestamp() and
     not exists(select from public.slots s where s.id=new.attempt))
 );
 return null;
end$$;
revoke all on function release_pool() from public;
create trigger close_outbound_lease after update of state on outbound_tasks for each row
 when(new.state in ('completed','partial','removed','unknown') and old.state='calling') execute function release_pool();
