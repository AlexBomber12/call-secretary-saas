-- Existing grants explicitly consented to the entire inbox. Preserve until expiry.
alter table ai_grants add column history boolean not null default true;
alter table ai_grants alter column history set default false;

-- Unlike origin_generation (chat delivery), authorship includes lab drafts.
alter table outbound_tasks add column author_generation uuid;
grant insert(author_generation) on outbound_tasks to cs_api;
create policy task_grant_scope on outbound_tasks as restrictive to cs_api
using (nullif(current_setting('app.task_grant',true),'') is null
       or author_generation=nullif(current_setting('app.task_grant',true),'')::uuid);
