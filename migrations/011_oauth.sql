create table oauth_pending(
 ticket text primary key, challenge text not null, state text not null,
 expires timestamptz not null default now()+interval '10 minutes');
create table oauth_secrets(
 digest text primary key,ws uuid not null,generation uuid not null,
 kind text not null check(kind in ('code','refresh','spent')),
 challenge text,expires timestamptz not null,
 foreign key(ws,generation) references ai_grants(ws,generation) on delete cascade);
alter table ai_grants add column access_until timestamptz;
grant select,insert,delete on oauth_pending to cs_api;
grant select,insert,delete,update(kind) on oauth_secrets to cs_api;
grant update(digest,access_until) on ai_grants to cs_api;
