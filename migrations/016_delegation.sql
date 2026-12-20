-- A new grant always starts without dispatch rights. Refresh retains its policy.
alter table ai_grants
 add column policy_revision uuid not null default gen_random_uuid(),
 add column countries text[] not null default '{}',
 add column daily_calls integer not null default 3 check(daily_calls between 1 and 10),
 add column daily_micro_eur bigint not null default 10000 check(daily_micro_eur between 1 and 200000);
grant update(policy_revision,countries,daily_calls,daily_micro_eur) on ai_grants to cs_api;

-- Keep attempt charges across revocation, replacement and answer deletion.
alter table outbound_tasks
 add column policy_revision uuid,
 add column delegated_at timestamptz,
 add column delegated_hold bigint check(delegated_hold between 1 and 200000),
 add check ((delegated_at is null)=(delegated_hold is null)),
 add check (delegated_at is null or (origin_generation is not null and policy_revision is not null and attempt is not null));
grant update(delegated_at,delegated_hold) on outbound_tasks to cs_api;
grant select on voice_profiles to cs_api;
create view delegation_usage with (security_invoker=true) as
 select count(*) as used_calls, coalesce(sum(greatest(delegated_hold,b.budget)),0)::bigint as used_micro_eur
 from outbound_tasks t left join budgets b on b.ws=t.ws and b.id=t.attempt where delegated_at >= date_trunc('day',clock_timestamp(),'UTC');
grant select on delegation_usage to cs_api;
