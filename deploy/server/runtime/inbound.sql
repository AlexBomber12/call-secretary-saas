-- Apply only to the private runtime after provisioning, with the controller off.
begin;
lock table pilot_route in access exclusive mode;
do $$ begin
 if not exists(select from pilot_route where not enabled and status='off' and applied=revision)
 then raise exception 'stop the pilot before installing inbound'; end if;
end $$;
alter table pilot_route add column if not exists inbound_assignment uuid;
grant update(inbound_assignment) on pilot_route to cs_api;
grant select on pilot_route to cs_voice;
create table if not exists pilot_reports(
 id uuid primary key references calls(id) on delete cascade, assignment uuid not null);
grant insert on pilot_reports to cs_voice;
grant select on pilot_reports to cs_api;
alter table bindings add column if not exists pilot_bot bigint,
 add column if not exists pending_chat bigint,
 add column if not exists proof_attempts integer not null default 0,
 add column if not exists tested_at timestamptz;
-- Existing installations may have probed the empty slots before Telegram was provisioned.
update vault_slots set state='empty' where target='telegram' and state='failed' and generation=0;
commit;
