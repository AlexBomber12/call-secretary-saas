-- Boot is permitted only for an acknowledged enable of the current assignment.
begin;
set local lock_timeout='4s';
lock table pilot_route in access exclusive mode;
do $$ begin
 if not exists(select from pilot_route where not enabled and status='off' and applied=revision)
 then raise exception 'close incoming calls first'; end if;
end $$;
alter table pilot_route add column if not exists confirmed_revision bigint;
grant update(confirmed_revision) on pilot_route to cs_gateway;
create or replace view incoming_ready as
 select a.id from assignments a
 join lines l on l.id=a.line and a.ver=l.ver
 join accounts u on u.ws=a.ws
 join assistants s on s.ws=a.ws
 where a.ended is null and not a.pooled and a.direct and l.state='active'
 and not u.disabled and s.settings->>'enabled'='true';
grant select on incoming_ready to cs_gateway,cs_api;
commit;
