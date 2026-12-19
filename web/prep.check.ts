import {test, expect} from '@playwright/test';

test('closed pilot makes no auth requests and accepts no invitations', async ({page}) => {
  const calls: string[] = [];
  page.on('request', r => {
    if (new URL(r.url()).origin !== 'http://127.0.0.1:4173' || r.url().includes('/api/')) calls.push(r.method());
  });
  await page.goto('http://127.0.0.1:4173/');
  for (const [locale, text] of [['ru','Приём звонков отключён'],['it','Chiamate disattivate'],['en','Calls disabled']]) {
    await page.locator('header select').selectOption(locale);
    await expect(page.getByRole('heading', {name:text})).toBeVisible({timeout:2000});
    await expect(page.locator('form,input')).toHaveCount(0);
  }
  expect(calls).toEqual([]);
});
