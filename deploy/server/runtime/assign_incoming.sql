-- stdin only. Bind the exact signed-in owner. No fallback or automatic reassignment.
begin;
set local lock_timeout='4s';
lock table pilot_route,lines,assignments in access exclusive mode;
set local app.owner_subject = :'subject';
set local app.line_did = :'did';
set local app.line_ingress = :'ingress';
set local app.pin = :'pin';
do $assign$
declare
 person accounts%rowtype;
 line_id uuid;
 route_id uuid := current_setting('app.pin')::uuid;
begin
 if not exists(select from pilot_route where not enabled and status='off' and applied=revision and revision=0)
 or exists(select from lines) or exists(select from assignments) or exists(select from slots)
 or exists(select from calls) or exists(select from outbound_tasks)
 or has_table_privilege('cs_voice','approved_outbound','select')
 then raise exception 'expected empty disabled service'; end if;
 select * into strict person from accounts where issuer='local:operator' and admin and not disabled
  and sub=current_setting('app.owner_subject') and ws is not null for update;
 insert into lines(did,ingress,secret_ref,state,ver)
 values(current_setting('app.line_did'),current_setting('app.line_ingress'),'ehiweb', 'active',1)
 returning id into line_id;
 insert into assignments(id,line,ws,ver,direct) values(route_id,line_id,person.ws,1,true);
 if not exists(select from incoming_ready where id=route_id)
 then raise exception 'unavailable workspace'; end if;
 insert into audit(actor,action,target) values(person.id,'incoming.assign',person.ws);
end $assign$;
commit;
