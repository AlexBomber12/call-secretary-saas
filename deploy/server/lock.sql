-- New cluster only. No account, line, provider key or application password.
alter role cs_api nologin;
alter role cs_voice nologin;
revoke connect on database family from public;
grant connect on database family to cs_api,cs_voice;
