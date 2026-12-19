create table metering(
 id uuid not null references slots,
 provider text check(provider in ('realtime','responses')),
 event text, input bigint not null check(input>=0), output bigint not null check(output>=0),
 primary key(provider,event));
create index metering_call on metering(id);
grant select,insert on metering to cs_api,cs_voice;

create table invoices(
 id uuid not null references slots, provider text check(provider in ('openai','carrier')),
 ref text, amount bigint not null check(amount between 1 and 1000000000),
 actor uuid not null, recorded timestamptz not null default now(),
 primary key(provider,ref), unique(id,provider));
grant select,insert on invoices to cs_api;

create view budgets as
select s.id,s.ws,s.state,s.started,s.rate,s.currency,s.hold+s.spent as estimate,
 i.invoiced,i.carrier,i.openai,greatest(s.hold+s.spent,i.invoiced) as budget
from slots s cross join lateral (
 select coalesce(sum(amount),0)::bigint invoiced,
 coalesce(sum(amount) filter(where provider='carrier'),0)::bigint carrier,
 coalesce(sum(amount) filter(where provider='openai'),0)::bigint openai
 from invoices where id=s.id) i;
grant select on budgets to cs_voice,cs_api;

create view charges as
select b.*,m.input,m.output,m.receipts from budgets b cross join lateral (
 select coalesce(sum(input),0)::bigint input,coalesce(sum(output),0)::bigint output,count(*) receipts
 from metering where id=b.id) m;
grant select on charges to cs_api;
