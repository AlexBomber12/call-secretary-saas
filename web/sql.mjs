import {PGlite} from '@electric-sql/pglite'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const db = new PGlite()
const run = async sql => (await db.query(sql)).rows
const one = async sql => Object.values((await run(sql))[0])[0]
try {
await db.exec(readFileSync('../migrations/001_init.sql','utf8'))
await db.exec('set role cs_api')
const claim=async i=>{
 await run("insert into invites(token,email) values ('t"+i+"','u"+i+"@example.invalid')")
 return one("select claim('t"+i+"','issuer','s"+i+"','u"+i+"@example.invalid')")
}
for(let i=1;i<=3;i++) await run("insert into lines(did,ingress,secret_ref) values ('+39060000"+i+"','line"+i+"','ref"+i+"')")
const a=await claim(1), b=await claim(2), c=await claim(3)
assert.equal(new Set([a,b,c]).size,3)
assert.equal(await claim(4),null)
assert.equal(await one("select count(*)::int from accounts"),3)
assert.equal(await one("select used from invites where token='t4'"),false)
assert.equal(await one("select claim('t1','issuer','other','u1@example.invalid')"),null)
assert.equal(await one("select count(*)::int from calls"),0)
for(const who of [a,b,a]){
 await db.exec("begin;select set_config('app.ws','"+who+"',true)")
 assert.equal(await one("select ws from assistants"),who)
 await db.exec(who===b?'rollback':'commit')
 assert.equal(await one("select count(*)::int from assistants"),0)
}
await db.exec("begin; select set_config('app.ws','"+a+"',true)")
await assert.rejects(run("insert into calls(ws,id,assignment,ver,settings) select '"+a+"',gen_random_uuid(),id,ver,'{}' from assignments where ws='"+b+"'"))
await db.exec('rollback')
assert.equal(await one("select count(*)::int from assistants"),0)
assert.equal(await one("select rolsuper or rolbypassrls from pg_roles where rolname=current_user"),false)
await db.exec('reset role')
for(const m of ['002_auth','003_privileges','004_expiry','005_member_access']) await db.exec(readFileSync('../migrations/'+m+'.sql','utf8'))
assert.equal(await one("select count(*)::int from assignments"),3)
assert.equal(await one("select count(*)::int from pg_class where relname in ('calls','utterances','bindings','outbox','challenges','assistants') and relrowsecurity and relforcerowsecurity"),6)
await db.exec('set role cs_api')
assert.equal(await one("select min(access_version) from accounts"),0)
await assert.rejects(run("update accounts set admin=true"))
await assert.rejects(run("update accounts set email='injected@example.invalid'"))
await db.exec('reset role')
await db.exec('set role cs_voice')
await assert.rejects(run("update accounts set disabled=true"))
await assert.rejects(run("select email from accounts"))
await assert.rejects(run("select chat from bindings"))
await assert.rejects(run("select claim('t4','issuer','s4','u4@example.invalid')"))
await db.exec("begin;select set_config('app.ws','"+a+"',true)")
const id=await one("insert into calls(id,ws,assignment,ver,settings) select gen_random_uuid(),ws,id,ver,'{}' from assignments where ws='"+a+"' returning id")
await db.exec('commit')
assert.equal(await one("select count(*)::int from calls"),0)
await db.exec("begin;select set_config('app.ws','"+b+"',true)")
assert.equal(await one("select count(*)::int from calls"),0)
await assert.rejects(run("insert into utterances values('"+b+"','"+id+"',1,'x')"))
await db.exec('rollback')
await db.exec("begin;select set_config('app.ws','"+b+"',true)")
await assert.rejects(run("insert into utterances values('"+a+"','"+id+"',1,'x')"))
await db.exec('rollback')
console.log("PASS T03 sequential capacity, T06 scope commit/rollback/error")
} catch(e){console.error(e.message,e.position);process.exitCode=1}finally{await db.close()}
