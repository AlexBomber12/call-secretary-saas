-- Fresh isolated cluster, executed by migrator.
create role cs_api login;
create role cs_voice login;
create role cs_claim nologin;
revoke create on schema public from public;
create table accounts(id uuid primary key default gen_random_uuid(), issuer text not null, sub text not null,
 email text not null, admin boolean not null default false, disabled boolean not null default false,
 ws uuid unique, unique(issuer,sub));
create table invites(token text primary key,id uuid unique default gen_random_uuid(),email text not null,
 expires timestamptz not null default now()+interval '1 day',used boolean not null default false);
create table sessions(token text primary key,uid uuid references accounts, issuer text,sub text,email text,invite text,
 expires timestamptz not null default now()+interval '10 minutes');
create table flows(state text primary key,browser text not null,nonce text not null,pkce text not null,invite text,
 expires timestamptz not null default now()+interval '5 minutes');
create table lines(id uuid primary key default gen_random_uuid(),did text unique not null check(did ~ '^\+390[0-9]{5,10}$'),
 ingress text unique not null check(ingress ~ '^[a-z0-9_-]{1,48}$'),secret_ref text not null,
 state text not null default 'available' check(state in ('available','pending','active','suspended','quarantine','retired')),
 ver int not null default 0,registered timestamptz);
create table assignments(id uuid primary key default gen_random_uuid(),line uuid not null references lines,ws uuid not null references accounts(ws),
 ver int not null,started timestamptz default now(),ended timestamptz, direct boolean default false,unique(ws,id,ver),unique(line,ver));
create unique index live_line on assignments(line) where ended is null;
create unique index live_ws on assignments(ws) where ended is null;
create table assistants(ws uuid primary key references accounts(ws),v int not null default 1,
 settings jsonb not null default '{"name":"Segreteria","language":"it","summary":"ru","voice":"marin","greeting":"","enabled":true,"days":30}');
create table challenges(ws uuid primary key,assignment uuid not null,ver int not null,browser text not null,
 digest text not null,expires timestamptz not null,attempts int not null default 3,verified uuid unique,
 foreign key(ws,assignment,ver) references assignments(ws,id,ver));
create table bindings(ws uuid references accounts(ws),id uuid default gen_random_uuid(),chat bigint check(chat>0),
 link text unique, browser text not null, expires timestamptz not null,confirmed boolean default false,full_text boolean default false,
 revoked timestamptz,primary key(ws,id));
create unique index current_chat on bindings(ws) where revoked is null;
create unique index single_chat on bindings(chat) where revoked is null;
create table calls(ws uuid not null,id uuid primary key,assignment uuid not null,ver int not null,settings jsonb not null,
 started timestamptz not null default now(),ended timestamptz,outcome text not null default 'active',binding uuid,
 caller text,summary text check(length(summary)<=4096),unique(ws,id),
 foreign key(ws,assignment,ver) references assignments(ws,id,ver),foreign key(ws,binding) references bindings(ws,id));
create unique index one_live on calls(ws) where ended is null;
create table utterances(ws uuid,id uuid,seq int,body text not null check(length(body)<=4096),primary key(ws,id,seq),
 foreign key(ws,id) references calls(ws,id) on delete cascade);
create table outbox(ws uuid,id uuid,binding uuid not null,primary key(ws,id),
 foreign key(ws,id) references calls(ws,id) on delete cascade,foreign key(ws,binding) references bindings(ws,id));
create table jobs(id uuid primary key,ws uuid not null,kind text not null default 'summary',state text not null default 'pending',
 due timestamptz not null default now(),attempts int not null default 0,fence uuid,
 foreign key(ws,id) references calls(ws,id) on delete cascade);
create table slots(id uuid primary key,ws uuid not null references accounts(ws),fence uuid not null default gen_random_uuid(),
 lease timestamptz not null default now()+interval '15 seconds',state text not null default 'active',
 started timestamptz not null default now(),hold bigint not null check(hold>=0),spent bigint not null default 0 check(spent>=0),
 rate text not null,currency text not null default 'EUR');
create unique index slot_ws on slots(ws) where state in ('active','blocked');
create table events(id uuid primary key,created timestamptz default now(),reason text not null);
create table audit(id uuid primary key default gen_random_uuid(),actor uuid,action text not null,target uuid,created timestamptz default now());
create table seen(id uuid primary key,created timestamptz default now());
create table usage_events(id uuid references slots,source text,units bigint not null check(units>=0),primary key(id,source));

do $$
declare t text;
begin
 foreach t in array array['assistants','challenges','bindings','calls','utterances','outbox'] loop
 execute format('alter table %I enable row level security',t);
 execute format('alter table %I force row level security',t);
 execute format('create policy own on %I using (ws=nullif(current_setting(''app.ws'',true),'''')::uuid) with check (ws=nullif(current_setting(''app.ws'',true),'''')::uuid)',t);
 end loop;
end$$;
grant select on accounts,lines,assignments,invites to cs_api,cs_claim;
grant select,insert,update,delete on sessions,flows,challenges,bindings,jobs,outbox to cs_api;
grant insert,update on invites,lines,assignments to cs_api;
grant insert,select on audit to cs_api;
grant select,delete on calls to cs_api;
grant update(summary) on calls to cs_api;
grant select on utterances,slots,events,usage_events to cs_api;
grant select,update on assistants to cs_api;
grant insert,update on accounts,assignments,lines,invites to cs_claim;
grant insert on assistants,audit to cs_claim;
grant select on accounts,assignments,lines,assistants,bindings to cs_voice;
grant select,insert,update on slots,calls,challenges to cs_voice;
grant select,insert on seen,usage_events,utterances,events,jobs to cs_voice;
grant update(hold,spent,state) on slots to cs_api;
grant update(state) on lines to cs_voice;
grant create on schema public to cs_claim;
create function claim(t text,i text,s text,e text) returns uuid language plpgsql security definer
 set search_path=pg_catalog,public,pg_temp as $$
declare l uuid; w uuid:=gen_random_uuid(); u uuid; n int;
begin
 perform 1 from public.invites where token=t and email=e and expires>clock_timestamp() and not used for update;
 if not found then return null; end if;
 select id into l from public.lines where state='available' order by did limit 1 for update skip locked;
 if not found then return null; end if;
 insert into public.accounts(issuer,sub,email,ws) values(i,s,e,w) on conflict(issuer,sub) do update set ws=w
 where accounts.ws is null and accounts.admin and not accounts.disabled returning id into u;
 if u is null then return null; end if;
 update public.lines set state='pending',ver=ver+1 where id=l returning ver into n;
 insert into public.assignments(line,ws,ver) values(l,w,n);
 perform set_config('app.ws',w::text,true);
 insert into public.assistants(ws) values(w);
 update public.invites set used=true where token=t;
 insert into public.audit(actor,action,target) values(u,'claim',l);
 return w;
end$$;
alter function claim(text,text,text,text) owner to cs_claim;
revoke create on schema public from cs_claim;
revoke all on function claim(text,text,text,text) from public;
grant execute on function claim(text,text,text,text) to cs_api;
