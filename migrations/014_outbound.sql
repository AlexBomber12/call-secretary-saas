-- Owner-approved, single attempt. The only possible lab destination is 700.
alter table outbound_tasks drop constraint outbound_tasks_state_check,
 add column attempt uuid unique,
 add column assignment uuid,
 add column line_version int,
 add column deadline timestamptz,
 add foreign key(ws,assignment,line_version) references assignments(ws,id,ver),
 add check(state in ('draft','cancelled','calling','completed','partial','unknown','removed')),
 add check(case when state in ('draft','cancelled')
   then num_nonnulls(attempt,assignment,line_version,deadline)=0
   else num_nonnulls(attempt,assignment,line_version,deadline)=4 end);
create unique index outbound_one_attempt on outbound_tasks(ws) where state='calling';
grant update(attempt,assignment,line_version,deadline) on outbound_tasks to cs_api;

-- Restrict voice to the short-lived approved instruction. Never grant access to drafts.
create view approved_outbound with (security_barrier=true) as
 select ws,attempt,assignment,line_version,title from outbound_tasks
 where ws=nullif(current_setting('app.ws',true),'')::uuid
 and state='calling' and deadline>clock_timestamp();
alter view approved_outbound owner to cs_api;
grant select on approved_outbound to cs_voice;

-- Keep results under call retention and deletion. Never copy a summary into the task.
create view task_feedback with (security_invoker=true) as
 select t.id,t.created,t.title,t.version,t.state,c.id as call_id,c.summary as result
 from outbound_tasks t left join calls c on (c.ws,c.id)=(t.ws,t.attempt);
grant select on task_feedback to cs_api;

-- The existing task trigger queues a versioned event in the same transaction.
-- A delayed summary can replace a partial result. Deletion also invalidates caches.
create function publish_task_feedback() returns trigger language plpgsql
 set search_path=pg_catalog,public,pg_temp as $$
begin
 if tg_op='DELETE' then
   update public.outbound_tasks set state='removed',version=version+1
    where ws=old.ws and attempt=old.id;
 else
   update public.outbound_tasks set version=version+1,
    state=case when new.outcome='complete' and btrim(new.summary)<>'' then 'completed' else 'partial' end
    where ws=new.ws and attempt=new.id and state in ('calling','partial');
 end if;
 return null;
end$$;
revoke all on function publish_task_feedback() from public;
create trigger task_answer after update of summary on calls for each row
 when(new.summary is not null and old.summary is distinct from new.summary)
 execute function publish_task_feedback();
create trigger task_erased after delete on calls for each row
 execute function publish_task_feedback();
