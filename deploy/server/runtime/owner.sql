-- Trusted local migration only. Explicit admin identity and separate internal workspace.
-- Caller supplies operator subject, verified destination, mailbox digest and SMTP sender via psql variables.
set local app.owner_subject = :'subject';
set local app.owner_address = :'address';
set local app.owner_digest = :'digest';
set local app.smtp_sender = :'sender';
do $owner$
declare
    owner_id uuid;
    owner_ws uuid;
    offer text := gen_random_uuid()::text;
    subject text := current_setting('app.owner_subject');
    address text := current_setting('app.owner_address');
    mailbox text := current_setting('app.owner_digest');
    sender text := current_setting('app.smtp_sender');
begin
    select id,ws into strict owner_id,owner_ws from accounts
     where admin and not disabled and issuer='local:operator' and sub=subject for update;
    if mailbox <> rtrim(translate(encode(sha256(convert_to(address,'UTF8')),'base64'),'+/','-_'),'=')
       or address <> lower(address) or position('@' in address)<2 then
       raise exception 'Invalid owner mailbox';
    end if;
    if exists(select from accounts where id=owner_id and email not in (subject||'@operator.invalid',address))
       or exists(select from login_identities where uid=owner_id and issuer='urn:family:email' and sub<>mailbox) then
       raise exception 'Refusing identity change';
    end if;
    update accounts set email=address where id=owner_id;
    insert into login_identities(issuer,sub,uid) values ('urn:family:email',mailbox,owner_id)
        on conflict(issuer,sub) do nothing;
    if not exists(select from login_identities where issuer='urn:family:email' and sub=mailbox and uid=owner_id) then
       raise exception 'Mailbox conflict';
    end if;
    if owner_ws is null then
        insert into invites(token,email,internal,outbound_only) values(offer,address,true,true);
        owner_ws := claim(offer,'local:operator',subject,address);
        if owner_ws is null then raise exception 'Owner workspace not created'; end if;
        insert into audit(actor,action,target) values(owner_id,'owner.enroll',owner_ws);
    end if;
    if not exists(select from provider_profiles where target='smtp') then
        insert into provider_profiles(target,version,settings)
            values ('smtp',1,jsonb_build_object('provider','proton','sender',sender,'slot','A'));
    elsif (select settings->>'sender' from provider_profiles where target='smtp' order by version desc limit 1) is distinct from sender then
        raise exception 'Refusing SMTP sender change';
    end if;
    update vault_slots set state='empty' where target in ('smtp','google') and slot='A' and state='failed' and generation=0;
    delete from pilot_ticket;
    delete from sessions where uid=owner_id;
    delete from mail_codes where email=address;
    delete from flows where linking;
end $owner$;
