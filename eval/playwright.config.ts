import { defineConfig } from '@playwright/test';
export default defineConfig({ testDir: '.', testMatch: /buildings\.spec\.ts/, timeout: 30 * 60 * 1000, workers: 1, reporter: 'list', outputDir: 'test-results' });
