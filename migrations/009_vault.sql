create table vault_slots(
 target text not null check(target in ('google','realtime','responses','telegram')),
 slot text not null check(slot in ('A','B')),
 generation bigint not null default 0 check(generation>=0),
 state text not null default 'empty' check(state in ('empty','pending','ready','failed')),
 primary key(target,slot));
insert into vault_slots(target,slot)
 select target,slot from unnest(array['google','realtime','responses','telegram']) target
 cross join unnest(array['A','B']) slot;
create table vault_values(
 target text not null,slot text not null,generation bigint not null check(generation>0),
 sealed bytea not null check(octet_length(sealed) between 44 and 540),
 primary key(target,slot),foreign key(target,slot) references vault_slots);
alter table vault_values enable row level security;
alter table vault_values force row level security;
create policy voice_keys on vault_values to cs_voice using(target='realtime') with check(target='realtime');
create policy api_keys on vault_values to cs_api using(target<>'realtime') with check(target<>'realtime');
grant select,insert,update on vault_values to cs_voice,cs_api;
alter table vault_slots enable row level security;
alter table vault_slots force row level security;
create policy voice_slots on vault_slots to cs_voice using(target='realtime') with check(target='realtime');
create policy api_read_slots on vault_slots for select to cs_api using(true);
create policy api_stage_slots on vault_slots for update to cs_api using(true)
 with check(target<>'realtime' or state='pending');
grant select,update(generation,state) on vault_slots to cs_voice,cs_api;
