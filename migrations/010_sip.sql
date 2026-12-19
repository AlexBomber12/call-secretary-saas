alter table lines drop constraint lines_state_check;
alter table lines add constraint lines_state_check check(state in
 ('available','pending','active','suspended','quarantine','retired','maintenance'));
create table sip_changes (
 id uuid primary key, line uuid not null references lines, epoch bigint not null check(epoch>0),
 actor uuid not null, prior_state text not null check(prior_state in ('available','suspended')),
 active bigint not null, previous bigint, command jsonb not null,
 outcome text not null check(outcome in ('pending','blocked','applied','restored','reverted','refused')),
 attempts int not null default 0, due timestamptz not null default now(), unique(line,epoch));
create unique index sip_pending on sip_changes(line) where outcome in ('pending','blocked');
grant select,insert,update(active,previous,outcome,due,attempts) on sip_changes to cs_api;
create view sip_status as
 select l.id as line,l.ingress,l.did,l.state,l.ver,coalesce(h.epoch,0) as epoch,
 coalesce(h.active,0) as active,h.previous,coalesce(h.outcome,'baseline') as outcome,
 coalesce((select max(version) from provider_profiles where target='sip-'||l.id::text),0) as draft
 from lines l left join lateral (select * from sip_changes where line=l.id order by epoch desc limit 1) h on true;
grant select on sip_status to cs_api;
