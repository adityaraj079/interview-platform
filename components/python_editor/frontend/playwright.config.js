import {defineConfig} from '@playwright/test';
export default defineConfig({testDir: './browser-tests', timeout: 120000, workers: 1,
  use: {headless: true},
  webServer: {command: 'npx vite --host 127.0.0.1', url: 'http://127.0.0.1:5173', reuseExistingServer: true}});
