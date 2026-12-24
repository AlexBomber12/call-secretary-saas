-- One final duration receipt per fenced call. A missing receipt is not zero usage.
create table live_receipts (
 id uuid primary key references slots,
 model text not null check(model in ('gpt-live-1.1','gpt-live-1.2')),
 active_ms integer not null check(active_ms between 1 and 305000)
);
grant insert on live_receipts to cs_voice;
grant select on live_receipts to cs_api;

create or replace view charges as
select b.*,m.input,m.output,m.receipts+(l.id is not null)::int as receipts,l.active_ms from budgets b
 left join live_receipts l on l.id=b.id
 cross join lateral (
 select coalesce(sum(input),0)::bigint input,coalesce(sum(output),0)::bigint output,count(*) receipts
 from metering where id=b.id) m;
