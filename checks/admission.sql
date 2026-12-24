-- Run only against the disposable four-member fixture.
begin;
do $$
declare a uuid; b uuid; c uuid; attempt uuid:=gen_random_uuid(); n int;
begin
 update internal_subscriptions set started=now()-interval '13 months' where line_optional;
 select count(*) into n from optional_coverage join internal_subscriptions using(ws)
 where monthly_micro_eur=0 and started<now()-interval '1 year';
 assert n=4;
 select ws into a from accounts where sub='u1';
 select ws into b from accounts where sub='u2';
 select ws into c from accounts where sub='u3';
 update admission_policy set concurrent=2,incoming_reserve=1;
 assert can_admit(a,100,true);
 insert into slots(id,ws,hold,rate,state) values(attempt,a,100,'test','blocked');
 assert not can_admit(b,100,true);
 assert can_admit(b,100,false);
 insert into slots(id,ws,hold,rate) values(gen_random_uuid(),b,100,'test');
 assert not can_admit(c,100,false);
 update slots set state='closed' where id=attempt;
 update slots set state='closed' where id=attempt;
 assert can_admit(c,100,false) and not can_admit(c,100,true);
 update admission_policy set concurrent=10,incoming_reserve=2;
 assert can_admit(c,100,true);
 assert not can_admit(c,200001,false);
 assert not can_admit(c,0,true);
 insert into live_receipts values(attempt,'gpt-live-1.2',900);
 assert (select active_ms=900 and receipts=1 from charges where id=attempt);
 assert (select active_ms is null from charges where ws=b and state='active');
end$$;
rollback;
