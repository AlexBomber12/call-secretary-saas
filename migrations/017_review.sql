-- Unknown legacy sessions remain fenced, even if they never reported media.
alter table slots add column media_started boolean not null default true;
alter table calls add column summary_unavailable boolean not null default false;
grant update(outcome,summary_unavailable) on calls to cs_api;

-- Country-level permissions cannot be upgraded to exact approvals implicitly.
update ai_grants set countries='{}',policy_revision=gen_random_uuid();
create table permitted_questions (
 ws uuid not null, generation uuid not null, number text not null,
 question text not null check(length(question) between 1 and 256),
 primary key(ws,generation,number,question),
 foreign key(ws,generation) references ai_grants(ws,generation) on delete cascade
);
alter table permitted_questions enable row level security;
alter table permitted_questions force row level security;
create policy own on permitted_questions using (ws=nullif(current_setting('app.ws',true),'')::uuid)
 with check (ws=nullif(current_setting('app.ws',true),'')::uuid);
grant select,insert,delete on permitted_questions to cs_api;

-- Preserve a zero-usage row for a new owner but return no row without scope.
create or replace view delegation_usage with (security_invoker=true) as
 select count(t.id) as used_calls, coalesce(sum(greatest(t.delegated_hold,b.budget)),0)::bigint as used_micro_eur
 from outbound_tasks t left join budgets b on b.ws=t.ws and b.id=t.attempt
 where t.delegated_at >= date_trunc('day',clock_timestamp(),'UTC')
 having nullif(current_setting('app.ws',true),'')::uuid is not null;

