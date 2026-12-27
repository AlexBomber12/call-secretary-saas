-- Owner-only opt-in for a blank, private installation after inbound.sql and telegram.sql.
-- Run with ON_ERROR_STOP. Input is supplied over stdin, never through process arguments.
begin;
set local lock_timeout='4s';
set local statement_timeout='15s';
lock table pilot_route,lines,assignments in access exclusive mode;
set local pilot.subject=:'subject';
set local pilot.did=:'did';
set local pilot.caller=:'caller';
set local pilot.bot=:'bot';
set local pilot.ingress=:'ingress';
set local pilot.assignment=:'assignment';

create table first_window(
  singleton boolean primary key default true check(singleton),
  assignment uuid not null references assignments,
  binding uuid not null,
  expected bytea,
  used timestamptz,
  check((used is null)=(expected is not null))
);
revoke all on first_window from public,cs_api,cs_voice,cs_gateway;

do $setup$
declare
  owner_id uuid;
  destination uuid;
  target_chat uuid;
  line_id uuid;
  pin uuid := current_setting('pilot.assignment')::uuid;
  caller_number text := current_setting('pilot.caller');
begin
  if not exists(select from pilot_route where not enabled and status='off' and revision=0 and applied=0)
     or exists(select from lines) or exists(select from assignments) or exists(select from slots)
     or exists(select from calls) or exists(select from outbound_tasks)
     or has_table_privilege('cs_voice','approved_outbound','select')
     or caller_number !~ '^\+[1-9][0-9]{6,14}$' or caller_number=current_setting('pilot.did')
  then raise exception 'Unexpected pilot state'; end if;

  select a.id,a.ws,b.id into strict owner_id,destination,target_chat
  from accounts a join assistants s using(ws) join bindings b using(ws)
  where a.issuer='local:operator' and a.sub=current_setting('pilot.subject')
    and a.admin and not a.disabled and s.settings->>'enabled'='true'
    and b.confirmed and b.revoked is null and b.tested_at is not null
    and b.pilot_bot=current_setting('pilot.bot')::bigint
  for update of a,b,s;

  insert into lines(did,ingress,secret_ref,state,ver)
    values(current_setting('pilot.did'),current_setting('pilot.ingress'),'pilot:dedicated','active',1)
    returning id into line_id;
  insert into assignments(id,line,ws,ver,direct) values(pin,line_id,destination,1,true);
  insert into first_window(assignment,binding,expected)
    values(pin,target_chat,sha256(convert_to(pin::text||caller_number,'UTF8')));
  insert into audit(actor,action,target) values(owner_id,'pilot.first.prepare',pin);
end $setup$;

-- Both the voice pulse and the gateway observation drive expiry. Admission also
-- checks time independently so a missing heartbeat cannot extend the window.
create function first_expiry() returns trigger language plpgsql
set search_path=pg_catalog,pg_temp as $expiry$
begin
  if not old.enabled and new.enabled and (old.revision<>0 or new.revision<>1 or new.issued is null)
  then raise exception 'Pilot already closed'; end if;
  if old.enabled and new.enabled and not coalesce(old.issued>clock_timestamp()-interval '120 seconds',false) then
    new.enabled:=false;
    new.revision:=old.revision+1;
    new.inbound_assignment:=null;
  end if;
  return new;
end $expiry$;
create trigger first_expiry before update on pilot_route for each row execute function first_expiry();

-- The marker is inserted by the voice service in its admission transaction
-- before AGI can answer. Refusal rolls back every row, including the slot.
create function first_admit() returns trigger language plpgsql security definer
set search_path=pg_catalog,pg_temp as $admit$
begin
  update public.first_window w set expected=null,used=clock_timestamp()
  from public.calls c join public.bindings b on b.ws=c.ws and b.id=c.binding
  where w.used is null and w.assignment=new.assignment and c.assignment=w.assignment
    and c.id=new.id and c.binding=w.binding and b.confirmed and b.revoked is null
    and w.expected=sha256(convert_to(w.assignment::text||c.caller,'UTF8'));
  if not found then raise exception 'Not admitted'; end if;
  update public.pilot_route set enabled=false,revision=revision+1,inbound_assignment=null
    where enabled and revision=1 and applied=revision and status='registered'
      and inbound_assignment=new.assignment and issued>clock_timestamp()-interval '120 seconds';
  if not found then raise exception 'Pilot closed'; end if;
  return new;
end $admit$;
revoke all on function first_admit() from public;
create trigger first_admit before insert on pilot_reports for each row execute function first_admit();
commit;
