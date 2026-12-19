-- Local migrator only, psql -v ON_ERROR_STOP=1 -v issuer=... -v subject=... -v email=...
begin;
lock table accounts in share row exclusive mode;
insert into accounts(issuer,sub,email,admin)
select :'issuer', :'subject', lower(:'email'),true
where not exists(select from accounts where admin)
and length(:'subject')>0 and length(:'issuer')>0 and position('@' in :'email')>1;
commit;
