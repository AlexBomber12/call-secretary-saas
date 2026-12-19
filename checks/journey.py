"""Run only on the private Compose network with fresh inventory."""
import requests, secrets, concurrent.futures
ORIGIN="https://localhost:8443"
BASE="http://api:8080/api/v1/"
def post(s,path,**data):
 return s.post(BASE+path,json=data,headers={'Origin':ORIGIN,'X-CSRF':'1','Idempotency-Key':secrets.token_hex(16)},timeout=10)
def login(n,invite=''):
 s=requests.Session()
 url=post(s,'auth/start',invite=invite).json()['url']
 r=s.get(url.replace(ORIGIN,'http://peer:8000')+'&who='+str(n),allow_redirects=False)
 callback=r.headers['Location'].replace(ORIGIN,'http://api:8080')
 for cookie in s.cookies:cookie.secure=False
 assert s.get(callback,allow_redirects=False).status_code==303
 for cookie in s.cookies:cookie.secure=False
 assert s.get(callback,allow_redirects=False).status_code==403
 return s
if __name__=='__main__':
 op=login(0)
 assert op.post(BASE+'admin/lines',json={}).status_code==403
 for n in range(1,4):
  assert post(op,'admin/lines',did='+39060000'+str(n),ingress='line'+str(n),secret_ref='sim'+str(n)).ok
 users=[login(i,post(op,'admin/invitations',email=f'u{i}@example.invalid').json()['invite']) for i in range(1,5)]
 for s in users:
  assert s.get(BASE+'calls').status_code==403
 for s in users[:2]:assert post(s,'enrollment/claim').ok
 with concurrent.futures.ThreadPoolExecutor(2) as pool:
  result=list(pool.map(lambda s:post(s,'enrollment/claim').status_code,users[2:]))
 assert sorted(result)==[200,409]
 for s in users:
  for c in s.cookies:c.secure=False
  r=s.get(BASE+'line')
  if r.ok:
   assert s.get(BASE+'admin/health').status_code==403
   assert post(s,'enrollment/claim').status_code==403
 print('PASS capacity race and callback replay')
 from caller import call
 import time,os
 owners={}
 for s in users:
  line=s.get(BASE+'line')
  if line.ok:owners[int(line.json()['did'][-1])]=s
 assert len(owners)==3
 def setup(i):
  s=owners[i]
  for forwarded in (False,True):
   r=post(s,'line/challenges')
   assert r.ok,r.status_code
   call(i,code=r.json()['code'])
   assert s.get(BASE+'line').json()['verified']
   assert post(s,'line/confirm',forwarded=forwarded).ok
   assert not post(s,'line/confirm',forwarded=forwarded).ok
  assert s.get(BASE+'calls').json()==[]
  settings=s.get(BASE+'assistant').json()
  settings['name']='desk'+str(i)
  assert s.patch(BASE+'assistant',json=settings,headers={'Origin':ORIGIN,'X-CSRF':'1'}).ok
  link=post(s,'telegram/link').json()['token']
  assert requests.post(BASE+'telegram/update',headers={'X-Telegram-Bot-Api-Secret-Token':os.environ['BOT_WEBHOOK']},json={'message':{'chat':{'type':'private','id':i},'from':{'id':i},'text':'/start '+link}}).ok
  assert post(s,'telegram/confirm',full=True).ok
 with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(setup,[1,2,3]))
 print('PASS two DTMF confirmations x3')
 print('return time',call(1,n=8))
 time.sleep(1)
 assert owners[1].get(BASE+'calls').json()[0]['summary']=='marker-8 / desk1'
 assert len(requests.get('http://peer:8000/capture').json())==1
 print('PASS first call and delivery')
