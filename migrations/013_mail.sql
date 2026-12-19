alter table vault_slots drop constraint vault_slots_target_check;
alter table vault_slots add constraint vault_slots_target_check
 check(target in ('google','realtime','responses','telegram','smtp'));
insert into vault_slots(target,slot) values ('smtp','A'),('smtp','B');

alter table provider_profiles drop constraint provider_profiles_target_check;
alter table provider_profiles add constraint provider_profiles_target_check
 check(target in ('google','realtime','responses','telegram','tariff','smtp') or target ~ '^sip-[a-f0-9-]{36}$');

-- Commit unknown before dispatch. No retry queue, addresses, message bodies or provider responses.
create table mail_attempts (
 id uuid primary key default gen_random_uuid(),
 provider text not null check(provider in ('proton','postmark')),
 version bigint not null check(version>=0),
 purpose text not null check(purpose in ('login','test')),
 started timestamptz not null default now(),
 outcome text not null default 'unknown' check(outcome in ('unknown','accepted','rejected','blocked'))
);
grant select,insert,update(outcome) on mail_attempts to cs_api;
