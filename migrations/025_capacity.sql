-- Installation policy, independent of the number of people or owned numbers.
-- Changes are operator-only. A missing row fails closed.
create table admission_policy(
 singleton boolean primary key default true check(singleton),
 concurrent integer not null check(concurrent>0),
 incoming_reserve integer not null check(incoming_reserve between 0 and concurrent),
 daily_micro_eur bigint not null check(daily_micro_eur>0),
 monthly_micro_eur bigint not null check(monthly_micro_eur>=daily_micro_eur)
);
insert into admission_policy(concurrent,incoming_reserve,daily_micro_eur,monthly_micro_eur)
 values(3,1,200000,1000000);
grant select on admission_policy to cs_voice;

-- Called after the short admission lock, before inserting a slot in the same transaction.
-- Reconnecting an already charged reservation does not acquire another permit.
create function can_admit(owner_ws uuid, reservation bigint, outgoing boolean)
 returns boolean language sql stable strict set search_path=pg_catalog,public,pg_temp as $$
 select reservation>0 and
    usage.busy < p.concurrent - case when outgoing then p.incoming_reserve else 0 end
    and usage.day_spend+reservation<=p.daily_micro_eur
    and usage.month_spend+reservation<=p.monthly_micro_eur
 from public.admission_policy p cross join (
   select count(*) filter(where state in ('active','blocked')) busy,
     coalesce(sum(budget) filter(where started>=date_trunc('month',now(),'UTC')),0) month_spend,
     coalesce(sum(budget) filter(where ws=owner_ws and started>=date_trunc('day',now(),'UTC')),0) day_spend
   from public.budgets where started>=date_trunc('month',now(),'UTC') or state in ('active','blocked')
 ) usage where p.singleton
$$;
revoke all on function can_admit(uuid,bigint,boolean) from public;
grant execute on function can_admit(uuid,bigint,boolean) to cs_voice;
