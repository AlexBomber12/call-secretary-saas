-- Separate website edit token. Consuming a booking invalidates stale forms without
-- revoking the dispatch revision or unrelated grants.
alter table ai_grants add edit_revision uuid not null default gen_random_uuid();
grant update(edit_revision) on ai_grants to cs_api;

-- A booking is an explicit capability. Existing drafts and grants remain inquiries.
alter table permitted_questions add booking boolean not null default false;
alter table outbound_tasks add booking boolean not null default false,
 add source_task uuid, add foreign key(ws,source_task) references outbound_tasks(ws,id)
 on delete set null (source_task),
 add check(source_task is null or (source_task<>id and source_call is null));
create index task_predecessor on outbound_tasks(ws,source_task) where source_task is not null;
alter table calls add resolution text check(resolution in ('confirmed','proposed','unverified'));
grant update(resolution) on calls to cs_api;

create or replace view approved_outbound with (security_barrier=true) as
 select ws,attempt,assignment,line_version,title,destination,booking from outbound_tasks
 where ws=nullif(current_setting('app.ws',true),'')::uuid
 and state='calling' and deadline>clock_timestamp();

create or replace view task_feedback with (security_invoker=true) as
 select t.id,t.created,t.title,t.version,t.state,c.id as call_id,c.summary as result,
 t.destination, t.origin_generation is not null as chat_required,
 exists(select from ai_subscriptions s where s.ws=t.ws and s.task=t.id
    and s.generation=t.origin_generation and s.expires>now()) as subscribed,
 t.booking, case when t.state='completed' then c.resolution
    when t.booking and t.state in ('partial','unknown') then 'unverified' end as resolution
 from outbound_tasks t left join calls c on (c.ws,c.id)=(t.ws,t.attempt);
