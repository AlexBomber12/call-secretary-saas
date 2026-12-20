-- Keep legacy extension-only drafts and workspace subscriptions intact.
alter table slots add column waiting_answer boolean not null default false;
alter table outbound_tasks add column destination text not null default '700'
 check(destination='700' or destination ~ '^[+][1-9][0-9]{6,14}$'),
 add column origin_generation uuid;
alter table ai_subscriptions drop constraint ai_subscriptions_pkey,
 add primary key(sid), add column task uuid,
 add column verified_at timestamptz, add column callback bytea, add column previous bytea, add column rotate_until timestamptz,
 add foreign key(ws,task) references outbound_tasks(ws,id) on delete cascade,
 add check((task is null)=(callback is null));
create unique index ai_workspace_feed on ai_subscriptions(ws) where task is null;
create unique index ai_task_feed on ai_subscriptions(ws,task) where task is not null;
grant update(verified_at,callback,previous,rotate_until) on ai_subscriptions to cs_api;

create or replace view task_feedback with (security_invoker=true) as
 select t.id,t.created,t.title,t.version,t.state,c.id as call_id,c.summary as result,
 t.destination, t.origin_generation is not null as chat_required,
 exists(select from ai_subscriptions s where s.ws=t.ws and s.task=t.id
    and s.generation=t.origin_generation and s.expires>now()) as subscribed
 from outbound_tasks t left join calls c on (c.ws,c.id)=(t.ws,t.attempt);

create or replace view approved_outbound with (security_barrier=true) as
 select ws,attempt,assignment,line_version,title,destination from outbound_tasks
 where ws=nullif(current_setting('app.ws',true),'')::uuid
 and state='calling' and deadline>clock_timestamp();

create or replace function queue_ai_event() returns trigger language plpgsql
 set search_path=pg_catalog,public,pg_temp as $$
declare
 target uuid;
begin
 if tg_argv[0]='task' then
   if new.origin_generation is not null then
     if new.state in ('draft','calling') then return new; end if;
     target := new.id;
   end if;
 elsif exists(select from public.outbound_tasks t where t.ws=new.ws
              and t.attempt=new.id and t.origin_generation is not null) then
   -- Avoid duplicate wakeups of a general message listener in another chat.
   return new;
 end if;
 insert into public.ai_events(ws,sid,kind,item,version)
 select s.ws,s.sid,tg_argv[0],new.id,coalesce((to_jsonb(new)->>'version')::integer,1)
 from public.ai_subscriptions s where s.ws=new.ws and s.expires>clock_timestamp()
 and s.task is not distinct from target for key share of s;
 return new;
end$$;
