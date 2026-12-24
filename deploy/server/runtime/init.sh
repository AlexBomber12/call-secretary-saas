#!/bin/sh
set -eu
psql -X -v ON_ERROR_STOP=1 -U postgres -d "$POSTGRES_DB" <<'SQL'
set password_encryption='scram-sha-256';
do $body$
declare r text;
begin
 if current_database()='family' then
   -- Outbound calling is unavailable in this profile. Remove the lab view owner.
   create role cs_outbound_locked nologin;
   alter view approved_outbound owner to cs_outbound_locked;
   revoke select on approved_outbound from cs_voice;
   create role cs_gateway login;
   create table pilot_ticket(digest text primary key, actor uuid unique not null references accounts, expires timestamptz not null);
   grant select,delete on pilot_ticket to cs_api;
   create table pilot_route (
      singleton boolean primary key default true check(singleton),
      revision bigint not null default 0,
      enabled boolean not null default false,
      issued timestamptz, applied bigint not null default 0,
      observed timestamptz, heartbeat timestamptz,
      status text not null default 'off' check(status in ('off','starting','registered','failed','blocked'))
   );
   insert into pilot_route default values;
   grant select,update(enabled,revision,issued) on pilot_route to cs_api;
   grant select,update(observed,applied,status) on pilot_route to cs_gateway;
   grant update(heartbeat) on pilot_route to cs_voice;
 elsif current_database()<>'receipts' then raise exception 'unknown db';
 end if;
 for r in select rolname from pg_roles where rolname in ('cs_api','cs_voice','cs_checkpoint','cs_gateway') loop
   execute format('alter role %I login password %L',r,pg_read_file('/run/secrets/'||r));
   execute format('grant connect on database %I to %I',current_database(),r);
 end loop;
end
$body$;
SQL
# Loaded by the final postmaster after initdb has stopped the bootstrap server.
printf '%s\n' 'local all postgres peer' 'local all all scram-sha-256' > "$PGDATA/pg_hba.new"
mv "$PGDATA/pg_hba.new" "$PGDATA/pg_hba.conf"
