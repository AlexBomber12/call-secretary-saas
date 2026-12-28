-- Requires inbound.sql + continuous.sql. No implicit recipient or gateway fallback.
-- Input via psql variables operator_id (account UUID), assignments (canonical JSON), approved (review checksum).
\if :{?managed_install}
\else
begin;
\endif
set local lock_timeout='4s';
set local password_encryption='scram-sha-256';
lock table pilot_route,lines,assignments in share row exclusive mode;
create table if not exists carrier_routes (
  like pilot_route including defaults including constraints,
  pin uuid primary key references assignments(id),
  carrier text not null check(carrier ~ '^[a-z][a-z0-9-]{0,47}$'),
  constraint pinned check(inbound_assignment is null or inbound_assignment=pin)
);
grant select,update(enabled,revision,issued,inbound_assignment) on carrier_routes to cs_api;
grant select,update(heartbeat) on carrier_routes to cs_voice;
set local app.operator_id = :'operator_id';
set local app.assignments = :'assignments';
set local app.approved = :'approved';
do $assign$
declare
 actor uuid := current_setting('app.operator_id')::uuid;
 batch jsonb := current_setting('app.assignments')::jsonb;
 item record;
 line_id uuid;
 login text;
 password text;
begin
 if encode(sha256(convert_to(current_setting('app.assignments'),'UTF8')),'hex')
    is distinct from current_setting('app.approved') then raise exception 'plan changed'; end if;
 if not exists(select from accounts where id=actor and admin and not disabled for update)
 or not exists(select from pilot_route where not enabled and status='off' and applied=revision)
 or has_table_privilege('cs_voice','approved_outbound','select')
 or jsonb_array_length(batch)=0
 then raise exception 'expected disabled legacy controller and an active operator'; end if;
 for item in select * from jsonb_to_recordset(batch) as r(
    assignment uuid, workspace uuid, carrier text, ingress text, did text)
 loop
   if item.assignment is null or item.assignment='00000000-0000-0000-0000-000000000000'
      or not exists(select from accounts where ws=item.workspace and not disabled for update)
      or exists(select from assignments where ws=item.workspace and ended is null)
   then raise exception 'invalid or occupied member'; end if;
   insert into lines(did,ingress,secret_ref,state,ver)
   values(item.did,item.ingress,item.ingress,'active',1) returning id into line_id;
   insert into assignments(id,line,ws,ver,direct)
   values(item.assignment,line_id,item.workspace,1,true);
   if not exists(select from incoming_ready where id=item.assignment)
   then raise exception 'inactive assistant'; end if;
   insert into carrier_routes(pin,carrier) values(item.assignment,item.carrier);
   -- Each gateway gets a new unprivileged login and a view of its row only.
   login := 'gate_'||replace(item.assignment::text,'-','');
   if to_regclass('pg_temp.installation_gate') is not null then
      select secret into strict password from pg_temp.installation_gate g where g.login='gate_'||replace(item.assignment::text,'-','');
   else
      password := pg_read_file('/run/secrets/'||login);
   end if;
   if password !~ '^[a-f0-9]{64}$' then raise exception 'invalid gateway key'; end if;
   execute format('create role %I login password %L',login,password);
   execute format('grant connect on database family to %I',login);
   execute format('create schema %I',login);
   execute format('grant usage on schema %I to %I',login,login);
   execute format('alter role %I set search_path=%I,pg_catalog',login,login);
   execute format('create view %I.pilot_route with (security_barrier=true) as
     select * from public.carrier_routes where pin=%L with local check option',login,item.assignment);
   execute format('create view %I.incoming_ready with (security_barrier=true) as
     select id from public.incoming_ready join public.carrier_routes on pin=id
     where id=%L and carrier=%L',login,item.assignment,item.carrier);
   execute format('grant select on %I.incoming_ready to %I',login,login);
   execute format('grant select,update(observed,applied,status,confirmed_revision) on %I.pilot_route to %I',login,login);
   insert into audit(actor,action,target) values(actor,'incoming.assign',item.workspace);
 end loop;
end $assign$;
\if :{?managed_install}
\else
commit;
\endif
