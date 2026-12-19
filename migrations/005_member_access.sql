-- Optimistic concurrency for administrative changes. No privilege to promote operators.
alter table accounts add column access_version integer not null default 0 check(access_version>=0);
grant update(disabled,access_version) on accounts to cs_api;
