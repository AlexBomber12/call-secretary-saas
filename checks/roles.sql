-- A single PostgreSQL session. No content should be printed on success.
select ws as one from assignments join lines on lines.id=line where did='+390600001' \gset
select ws as two from assignments join lines on lines.id=line where did='+390600002' \gset
select id as first_call from calls where ws=:'one' limit 1 \gset
set role cs_api;
do $$begin
 assert not exists(select from pg_roles where rolname in ('cs_api','cs_voice','cs_claim') and (rolsuper or rolbypassrls));
 assert not exists(select from pg_class where relname in ('calls','utterances','bindings','outbox','challenges','assistants') and (not relrowsecurity or not relforcerowsecurity or relowner=current_user::regrole));
 assert not pg_has_role(current_user,'cs_claim','member');
 assert has_function_privilege(current_user,'claim(text,text,text,text)','execute');
 assert not has_function_privilege('cs_voice','claim(text,text,text,text)','execute');
 assert not has_column_privilege('cs_voice','bindings','chat','select');
 assert not exists(select from calls);
end$$;
begin;
select set_config('app.ws',:'one',true) as scope \gset
do $$begin assert exists(select from calls);end$$;
commit;
do $$begin assert not exists(select from calls);end$$;
begin;
select set_config('app.ws',:'two',true) as scope \gset
do $$begin
 assert not exists(select from calls);
 assert not exists(select from utterances);
 assert not exists(select from outbox);
 update calls set summary='forbidden';
 assert not found;
end$$;
rollback;
do $$begin assert not exists(select from assistants);end$$;
reset role;
set role cs_voice;
begin;
select set_config('app.ws',:'two',true) as scope \gset
select set_config('test.target',:'first_call',true) as target \gset
select set_config('test.other',:'one',true) as other \gset
do $$begin
 begin
 insert into utterances values(current_setting('app.ws')::uuid,current_setting('test.target')::uuid,99,'invalid');
 raise exception 'cross-workspace FK accepted';
 exception when foreign_key_violation then null;
 end;
 begin
 insert into utterances values(current_setting('test.other')::uuid,current_setting('test.target')::uuid,99,'invalid');
 raise exception 'RLS missing';
 exception when insufficient_privilege then null;
 end;
end$$;
rollback;
do $$begin assert not exists(select from utterances);end$$;
reset role;
