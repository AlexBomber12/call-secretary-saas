import {test, expect} from '@playwright/test';
for (const width of [360,1280]) for(const locale of ['ru','it','en']){
 test(locale+width,async({page})=>{
  await page.setViewportSize({width,height:820});
  await page.route('**/api/v1/me',r=>r.fulfill({status:401,json:{}}))
  await page.goto('http://127.0.0.1:4173/');
  await page.locator('header select').selectOption(locale);
  await expect(page.getByRole('heading',{level:1})).toBeVisible()
  await expect(page.locator('input')).toHaveAccessibleName(/.+/)
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  await page.screenshot({path:'test-results/'+locale+width+'.png'})
 })
}
