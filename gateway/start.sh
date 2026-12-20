#!/bin/sh
set -eu
mkdir -p /var/spool/asterisk/events /var/run/asterisk /var/lib/asterisk/sounds /var/log/asterisk
cp /gateway/*.conf /etc/asterisk/
chmod +x /gateway/control.py
espeak-ng -v it -w /tmp/local.wav 'Servizio non disponibile. Riprova più tardi.'
python3 - <<'PY'
import wave,struct
w=wave.open('/tmp/local.wav')
data=w.readframes(w.getnframes())
samples=struct.unpack('<%dh'%(len(data)//2),data)
with open('/gateway/fallback.sln','wb') as f:
 for i in range(len(samples)*8000//w.getframerate()):f.write(struct.pack('<h',samples[i*w.getframerate()//8000]))
PY
(while sleep 10; do python3 /gateway/control.py replay; done) &
if [ "${PBX_MODE:-}" = synthetic ]; then
  export SIP_FIXTURE="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  cat /gateway/lab-endpoint.inc >> /etc/asterisk/pjsip.conf
  cat /gateway/lab-outbound.inc >> /etc/asterisk/extensions.conf
  python3 /gateway/manage.py prepare
  echo '#include "family-managed.conf"' >> /etc/asterisk/pjsip.conf
  (unset PBX_KEY CONTROL_KEY; exec python3 /offline/registrar.py) &
  (unset CONTROL_KEY; exec python3 /gateway/manage.py serve) &
  unset SIP_FIXTURE PBX_KEY
fi
exec asterisk -f -q

