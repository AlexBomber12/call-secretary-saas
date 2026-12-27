-- Pairing must also work while the voice route is absent.
begin;
set local lock_timeout='4s';
set local statement_timeout='15s';
lock table pilot_route in access exclusive mode;
do $$ begin
 if not exists(select from pilot_route where not enabled and status='off' and applied=revision)
 then raise exception 'stop the pilot before installing Telegram'; end if;
end $$;
alter table bindings add column if not exists pilot_bot bigint,
 add column if not exists pending_chat bigint,
 add column if not exists proof_attempts integer not null default 0,
 add column if not exists tested_at timestamptz;
-- Existing installations may have probed the empty slots before Telegram was provisioned.
update vault_slots set state='empty' where target='telegram' and state='failed' and generation=0;
commit;
