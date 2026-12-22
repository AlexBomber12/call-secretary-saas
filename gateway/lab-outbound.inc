
; Synthetic caller media lasts up to 120s. Allow setup and SIP teardown on both legs.
[cs-place]
exten => _1.,1,Set(TIMEOUT(absolute)=150)
 same => n,AGI(/gateway/control.py,place,${EXTEN:1})
 same => n,GotoIf($["${CS_TARGET}"=""]?done)
 same => n,Dial(${CS_TARGET},8)
 same => n(done),Hangup()

[lab-answer]
; The SIP Request-URI selects the independent PCM marker on the called leg.
exten => +15145550123,1,Set(HZ=2020)
 same => n,Goto(700,1)
exten => +14165550124,1,Set(HZ=2040)
 same => n,Goto(700,1)
exten => _+X.,1,Goto(700,1)
exten => 700,1,Answer()
 same => n,Wait(0.5)
 same => n,PlayTones(${IF($["${HZ}"=""]?2000:${HZ})})
 same => n,Wait(1.5)
 same => n,Hangup()

[outbound]
exten => _X.,1,Set(TIMEOUT(absolute)=140)
 same => n,AGI(/gateway/control.py,outbound,${EXTEN})
 same => n,GotoIf($["${CALL_UUID}"=""]?done)
 same => n,AudioSocket(${CALL_UUID},voice:9092)
 same => n(done),Hangup()
