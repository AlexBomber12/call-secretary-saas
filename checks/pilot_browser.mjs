import { chromium } from "playwright";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const browser = await chromium.launch({executablePath:'/usr/bin/chromium', args:['--no-sandbox','--disable-dev-shm-usage']});
try {
 const page=await browser.newPage({ignoreHTTPSErrors:true,viewport:{width:360,height:800}});
 page.setDefaultTimeout(20000);
 page.on("response", r=>{
   if(r.status()>=400 && r.url().includes("/api/v1/"))console.error("site-response",r.status(),new URL(r.url()).pathname.split("/")[3]);
 });
 const ticket=readFileSync(0,"utf8").trim();
 const origin="https://hellofor.me";
 if(process.argv[2]==="member"){
   await page.context().addCookies([{url:origin,name:"__Host-cs",value:ticket,secure:true,httpOnly:true}]);
   await page.goto(origin);
   await page.locator("main > button").click();
   await page.locator("nav.primary").waitFor();
   assert.equal(await page.locator("button[data-page]").count(),3);
   for(const [path,status] of [["admin/members",403],["admin/pilot",401],["mcp",404]]){
     assert.equal((await page.request.get(origin+"/api/v1/"+path)).status(),status);
   }
   await page.locator(".account").click();
   await page.locator("[data-page='13']").click();
   await page.locator(".preferences .assistant").waitFor();
   await page.locator("[data-page='15']").click();
   await page.locator('form.row input[type=tel]').fill("+12025550123");
   await page.locator("form.row input[aria-label]").fill("Check opening hours");
   await page.locator("form.row button").click();
   await page.locator("[data-task=draft]").waitFor();
   await page.reload();
   await page.locator("[data-page='15']").click();
   await page.locator("[data-task=draft]").waitFor();
   const tasks=await (await page.request.get(origin+"/api/v1/tasks")).json();
   assert.equal(tasks.length,1);
   const dial=await page.request.post(origin+"/api/v1/tasks/"+tasks[0].id+"/confirm",{
     headers:{origin,"x-csrf":"1"},data:{version:tasks[0].version}
   });
   assert.equal(dial.status(),404);
   page.once("dialog", dialog=>dialog.accept());
   await page.locator("[data-task=draft] button").click();
   await page.locator("[data-task=cancelled]").waitFor();
 }else{
 if(process.argv[2]==="site"){

   await page.goto(origin);
   await page.locator(".hero video").waitFor({state:"attached"});
   assert.equal(await page.title(),"hellofor.me — ИИ-ассистент для входящих и исходящих звонков");
   assert.equal((await page.locator(".brand").innerText()).trim(),"hellofor.me");
   for(const name of ["lucide","onest"]){
     const license=await page.request.get(origin+"/"+name+"-LICENSE.txt");
     assert.equal(license.status(),200);
     assert.match(await license.text(),/Copyright/i);
   }
   const wrongHost=await page.request.get(origin+"/",{headers:{Host:"calls.alexbomber.com"}});
   assert.equal(wrongHost.status(),421);
   assert.equal(await page.locator("#sign-in").count(),0);
   await page.route("**/api/v1/auth/options", route=>route.fulfill({status:503,json:{}}),{times:1});
   await page.locator('header a[href="/login"]').click();
   await page.locator('dialog [role=status] button').waitFor();
   assert.equal(await page.locator("#sign-in form,#sign-in p").count(),0);
   await page.locator('dialog [role=status] button').click();
   await page.locator("#sign-in").waitFor();
   await page.locator("[data-email=open]").waitFor();
   assert.equal(await page.locator("video").count(),1);
   await page.keyboard.press("Escape");
   await page.locator("#sign-in").waitFor({state:"detached"});
   let release;
   const pending=new Promise(done=>{release=done});
   await page.route("**/api/v1/auth/email/start",async route=>{
     await pending;
     await route.fulfill({status:200,json:{}});
   },{times:1});
   await page.locator('header a[href="/login"]').click();
   await page.locator("[data-email=open]").click();
   await page.locator("[data-email=address]").fill("delayed@example.invalid");
   const started=page.waitForRequest(r=>r.url().endsWith("/auth/email/start"));
   await page.locator("[data-email=start]").click();
   await started;
   await page.keyboard.press("Escape");
   await page.locator("#sign-in").waitFor({state:"detached"});
   await page.locator('header a[href="/login"]').click();
   const handled=page.waitForResponse(r=>r.url().endsWith("/auth/email/start"));
   release();
   await (await handled).finished();
   await page.locator("[data-email=open]:enabled").waitFor();
   assert.equal(await page.locator("[data-email=code]").count(),0);
   await page.goto(origin+"/login");
   await page.locator("[data-email=open]").waitFor();
   assert.equal(await page.locator("video").count(),0);
   for(const slug of ["support","terms","privacy","refunds","cookies"]){
     const result=await page.request.get(origin+"/it/"+slug+".html");
     assert.equal(result.status(),200);
     assert((await result.text()).includes("mailto:support@hellofor.me"));
   }
   await page.goto(origin+"/admin");
   assert.equal(await page.locator("[data-admin=login]").count(),0);
   const failed=[];
   page.on("response", r=>{
     if(r.url().includes("/api/v1/admin/") && !r.ok()) failed.push(new URL(r.url()).pathname);
   });
   await page.locator("[data-email=open]").click();
   await page.locator("[data-email=address]").fill("owner@example.invalid");
   await page.locator("[data-email=start]").click();
   await page.locator("[data-email=code]").waitFor();
   // Only the external mail proof is synthetic. The server verifies the
   // browser, expiry, attempt count, account and role itself.
   await page.context().addCookies([{url:origin,name:"__Host-mail",value:ticket,secure:true,httpOnly:true}]);
   await page.locator("[data-email=code]").fill("314159");
   await page.locator("[data-email=verify]").click();
   await page.locator("[data-admin=members]").waitFor();
   await page.locator(".account").click();
   await page.locator("[data-page='13']").click();
   await page.locator("[data-bot]").waitFor();
   await page.locator("[data-methods] [data-google-status]").waitFor();
   await page.goto(origin);
   await page.locator(".account").click();
   await page.locator("[data-page='13']").click();
   await page.locator("[data-methods]").getByText("owner@example.invalid").waitFor();
   await page.locator(".account").click();
   await page.locator("[data-page='14']").click();
   await page.locator("[data-admin=members]").waitFor();
   const form=page.locator("article").filter({has:page.locator("input[type=email]")});
   await page.locator("[data-invite] summary").click();
   await form.locator("input[type=email]").fill("member@example.invalid");
   await form.getByTestId("internal-plan").check();
   await form.locator("input[type=checkbox]").nth(1).check();
   await form.locator("button").first().click();
   await page.getByText("member@example.invalid",{exact:true}).waitFor();
   for(const name of ["numbers","mail","integrations","charges","asterisk"]){
     await page.locator("[data-panel="+name+"]").click();
     await page.locator("[data-panel="+name+"][aria-pressed=true]").waitFor();
   }
   assert.deepEqual(failed,[]);
   await page.locator('a[href="/pilot"]').click();
 }else{
   await page.goto("https://web:8443/pilot");
   await page.locator("input").fill(ticket);
   await page.getByText("Войти",{exact:true}).click();
 }
 await page.getByText("АТС выключена",{exact:true}).waitFor();
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.getByText("Запустить АТС",{exact:true}).click();
 await page.getByText("Подтвердить",{exact:true}).click();
 await page.getByText("Регистрация подтверждена",{exact:true}).waitFor();
 await page.setViewportSize({width:1280,height:800});
 await page.getByText("Откатить",{exact:true}).click();
 await page.getByText("Подтвердить",{exact:true}).click();
 await page.getByText("АТС выключена",{exact:true}).waitFor();
 await page.getByText("Выйти",{exact:true}).click();
 if(process.argv[2]==="site") await page.locator('a[href="/admin"]').last().waitFor();
 else await page.locator("input").waitFor();
 }
} catch(error) {
 const line=String(error.stack).match(/pilot_browser\.mjs:(\d+):/);
 console.error("site-check",line?.[1]||0);
 throw error;
} finally { await browser.close(); }
