-- Inbox cursors follow admission order. Wall timestamps can move backwards.
-- Backfill preserves the exact ordering of the previous (started, id) cursor.
-- Use a separate negative range so that replay never resets the identity.
do $$
begin
  set local lock_timeout='4s';
  lock table calls in access exclusive mode;
  if not exists (select from pg_attribute where attrelid='calls'::regclass
                 and attname='arrival' and not attisdropped) then
    alter table calls add column arrival bigint;
    with history as (
      select id, -row_number() over (order by started desc, id desc) as position
      from calls
    )
    update calls c set arrival=h.position from history h where h.id=c.id;
    alter table calls alter column arrival set not null;
    alter table calls alter column arrival add generated always as identity;
    create unique index calls_inbox_order on calls(ws,arrival desc);
  end if;
  if not exists (select from pg_attribute where attrelid='calls'::regclass
      and attname='arrival' and attnotnull and attidentity='a'
      and atttypid='bigint'::regtype and not attisdropped) then
    raise exception 'Unexpected inbox order schema';
  end if;
end $$;
