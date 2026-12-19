-- Run only in the separate checkpoint cluster. Never restore with family_test.
create role cs_checkpoint login;
revoke create on schema public from public;
create table public.checkpoints(
 start_byte bigint primary key check(start_byte>=0),
 end_byte bigint unique not null check(end_byte>start_byte),
 parent_digest text not null check(length(parent_digest)=43),
 digest text not null check(length(digest)=43)
);
create function public.require_successor() returns trigger language plpgsql
set search_path=pg_catalog,public,pg_temp as $$
declare last_row public.checkpoints%rowtype;
begin
 select * into last_row from public.checkpoints order by end_byte desc limit 1;
 if new.start_byte<>coalesce(last_row.end_byte,0)
    or new.parent_digest<>coalesce(last_row.digest,'47DEQpj8HBSa-_TImW-5JCeuQeRkm5NMpJWZG3hSuFU') then
    raise exception 'invalid checkpoint';
 end if;
 return new;
end$$;
revoke all on function public.require_successor() from public;
create trigger require_successor before insert on public.checkpoints
 for each row execute function public.require_successor();
grant select,insert on public.checkpoints to cs_checkpoint;
