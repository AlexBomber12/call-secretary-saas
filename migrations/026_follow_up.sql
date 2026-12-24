-- Owner-only context pointer. No copying message text, destination or authority.
alter table outbound_tasks add source_call uuid,
 add foreign key(ws,source_call) references calls(ws,id) on delete set null (source_call);
create index task_source on outbound_tasks(ws,source_call) where source_call is not null;
