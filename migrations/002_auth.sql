create table link_index(link text primary key,ws uuid not null references accounts(ws),expires timestamptz not null);
create table actions(actor uuid,key text,primary key(actor,key));
grant select,insert,delete on link_index,actions to cs_api;
