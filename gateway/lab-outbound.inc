
[lab-answer]
exten => 700,1,Answer()
 same => n,Wait(0.5)
 same => n,PlayTones(2000)
 same => n,Wait(1.5)
 same => n,Hangup()

[outbound]
exten => _X.,1,Set(TIMEOUT(absolute)=15)
 same => n,AGI(/gateway/control.py,outbound,${EXTEN})
 same => n,GotoIf($["${CALL_UUID}"=""]?done)
 same => n,AudioSocket(${CALL_UUID},voice:9092)
 same => n(done),Hangup()
