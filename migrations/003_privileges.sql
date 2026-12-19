revoke select on accounts,bindings from cs_voice;
grant select(ws,disabled) on accounts to cs_voice;
grant select(ws,id,confirmed,revoked) on bindings to cs_voice;
revoke update(state) on lines from cs_voice;
-- SELECT FOR UPDATE requires UPDATE privilege on at least one column.
grant update(registered) on lines to cs_voice;
