import {defineConfig} from '@playwright/test';
export default defineConfig({workers:1,use:{launchOptions:{executablePath:process.env.BROWSER_PATH,args:['--disable-background-networking']}},webServer:{command:'npx --no-install vite preview --host 127.0.0.1',port:4173}})
