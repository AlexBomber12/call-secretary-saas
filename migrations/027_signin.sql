-- Primary and explicitly linked credentials share one uniqueness boundary.
create table login_identities(
    issuer text not null, sub text not null, uid uuid not null references accounts(id) on delete cascade,
    primary key(issuer,sub), unique(uid,issuer)
);
insert into login_identities select issuer,sub,id from accounts;
grant select,insert on login_identities to cs_api;
create function record_primary_identity() returns trigger language plpgsql security definer
set search_path=pg_catalog,pg_temp as $$
begin
    insert into public.login_identities values(new.issuer,new.sub,new.id);
    return new;
end $$;
revoke all on function record_primary_identity() from public;
create trigger account_primary_identity after insert on accounts
    for each row execute function record_primary_identity();
alter table flows add column linking boolean not null default false;
alter table mail_codes add column link_session text;
