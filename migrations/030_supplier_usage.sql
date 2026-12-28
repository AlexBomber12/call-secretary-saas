-- Additive. Never price old calls using a later price book. EUR holds remain
-- available for admission/recovery. Published OpenAI rates are in micro-USD.
alter table slots add column if not exists price_book text,
 add column if not exists initial_hold bigint check(initial_hold>=0),
 add column if not exists report_skipped boolean not null default false;
grant update(report_skipped) on slots to cs_api;
alter table metering add column if not exists model text,
 add column if not exists cached bigint, add column if not exists written bigint;

-- Statement-confirmed recurring charges belong to a line, not its current
-- recipient. No statement text, phone number or customer identity is stored.
create table if not exists line_fees(
 line uuid references lines, period date not null check(extract(day from period)=1),
 amount bigint not null check(amount between 0 and 1000000000),
 ref text unique not null, actor uuid not null, recorded timestamptz not null default now(),
 primary key(line,period));
grant select,insert on line_fees to cs_api;

-- Versioned Standard, short text, 30 min cache, audio-only. Preserve this
-- branch when adding future books. Do not combine SIP, USD or invoice amounts.
create or replace view charges as
select b.*,m.input,m.output,m.receipts+(l.id is not null)::int as receipts,l.active_ms,
 p.live_usd,p.astra_usd,
 (p.live_usd is null or p.astra_usd is null)::int as unpriced,
 s.price_book,
 coalesce(s.initial_hold,ev.units,b.estimate) as reserved_eur
from budgets b join slots s on s.id=b.id
 left join usage_events ev on ev.id=s.id and ev.source=s.rate
 left join live_receipts l on l.id=b.id
 cross join lateral (
 select coalesce(sum(input),0)::bigint input,coalesce(sum(output),0)::bigint output,count(*) receipts,
 count(*) filter(where provider='responses') reports,
 max(case when provider='responses' and model='gpt-6.3-astra'
   and input between 1 and 16384 and output between 1 and 1200
   then case
     when cached between 0 and input and written between 0 and input-cached
       then (input-cached-written)*8 + (cached*2+4)/5 + written*10 + output*40
     -- Astra cannot cache fewer than 1,024 input tokens. Only infer omitted
     -- counters for these short requests, with no evidence of cache usage.
     when input<1024 and coalesce(cached,0)=0 and coalesce(written,0)=0
       then input*8 + output*40
   end end) report_cost
 from metering where id=b.id) m
 cross join lateral (
 select case when s.price_book='openai-standard-2026-12' and l.model='gpt-live-1.2'
    then (l.active_ms::bigint*50000+59999)/60000 end live_usd,
 case when s.price_book='openai-standard-2026-12' then
    case when s.report_skipped and m.reports=0 then 0::bigint
         when not s.report_skipped and m.reports=1 then m.report_cost end end astra_usd
 ) p;
