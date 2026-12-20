-- Explicit sponsorship only. Existing invitations and accounts keep their terms.
alter table invites add column internal boolean not null default false;
create table internal_subscriptions(
 id uuid primary key default gen_random_uuid(),
 ws uuid not null references accounts(ws),
 -- Audit ID only. Restore destroys invitation credentials.
 invitation uuid unique not null,
 offer_version integer not null default 1 check(offer_version=1),
 monthly_micro_eur bigint not null default 0 check(monthly_micro_eur=0),
 started timestamptz not null default clock_timestamp(),
 ended timestamptz check(ended>=started)
);
create unique index active_internal on internal_subscriptions(ws) where ended is null;
alter table internal_subscriptions enable row level security;
alter table internal_subscriptions force row level security;
create policy own on internal_subscriptions
 using (ws=nullif(current_setting('app.ws',true),'')::uuid);
grant select on internal_subscriptions to cs_api;
grant insert on internal_subscriptions to cs_claim;

-- Keep the existing capacity locks and one-use claim in the same transaction.
alter function claim(text,text,text,text) rename to claim_base;
revoke execute on function claim_base(text,text,text,text) from cs_api;
grant create on schema public to cs_claim;
create function claim(t text,i text,s text,e text) returns uuid language plpgsql security definer
 set search_path=pg_catalog,public,pg_temp as $$
declare w uuid;
begin
 w := public.claim_base(t,i,s,e);
 if w is not null then
   insert into public.internal_subscriptions(ws,invitation)
   select w,id from public.invites where token=t and internal;
 end if;
 return w;
end$$;
alter function claim(text,text,text,text) owner to cs_claim;
revoke create on schema public from cs_claim;
revoke all on function claim(text,text,text,text) from public;
grant execute on function claim(text,text,text,text) to cs_api;
