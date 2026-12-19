-- Append only. Values are validated non-secret configuration, never provider keys.
create table provider_profiles(
 target text not null check(target in ('google','realtime','responses','telegram','tariff') or target ~ '^sip-[a-f0-9-]{36}$'),
 version bigint not null check(version>0),
 settings jsonb not null check(jsonb_typeof(settings)='object'),
 primary key(target,version));
grant select,insert on provider_profiles to cs_api;
create view voice_profiles as select * from provider_profiles where target in ('realtime','tariff');
grant select on voice_profiles to cs_voice;
