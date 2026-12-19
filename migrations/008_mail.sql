-- Stop on preexisting duplicates. Never silently link identities.
create unique index account_mailbox on accounts(lower(email));
create table mail_codes(
 email text primary key, browser text unique not null, verifier text not null,
 invite text, uid uuid, access_version integer,
 issued timestamptz not null default now(), expires timestamptz not null default now()+interval '5 minutes',
 window_start timestamptz not null default now(), sends int not null default 1,
 attempts int not null default 5 check(attempts between 0 and 5),
 check((uid is null)<>(invite is null)));
grant select,insert,update,delete on mail_codes to cs_api;
