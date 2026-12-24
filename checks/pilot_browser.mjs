import { chromium } from "playwright";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const browser = await chromium.launch({executablePath:'/usr/bin/chromium', args:['--no-sandbox','--disable-dev-shm-usage']});
try {
 const page=await browser.newPage({ignoreHTTPSErrors:true,viewport:{width:360,height:800}});
 page.setDefaultTimeout(20000);
 const ticket=readFileSync(0,"utf8").trim();
 if(process.argv[2]==="site"){
   const origin="https://calls.alexbomber.com";
   await page.goto(origin);
   await page.locator(".hero video").waitFor({state:"attached"});
   await page.locator("#sign-in").waitFor();
   await page.goto(origin+"/admin");
   await page.locator("[data-admin=login] input").fill(ticket);
   await page.locator("[data-admin=login] button").click();
   await page.locator("[data-admin=members]").waitFor();
   for(const name of ["numbers","mail","integrations","charges","asterisk"]){
     await page.locator("[data-panel="+name+"]").click();
     await page.locator("[data-panel="+name+"][aria-pressed=true]").waitFor();
   }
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
 await page.locator("input").waitFor();
} finally { await browser.close(); }
