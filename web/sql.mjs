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
console.log("PASS T03 sequential capacity, T06 scope commit/rollback/error")
} catch(e){console.error(e.message,e.position);process.exitCode=1}finally{await db.close()}
