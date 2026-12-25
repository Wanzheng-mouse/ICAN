import { defineConfig, devices } from '@playwright/test';

/**
 * 浏览器级 E2E（方案八十五~八十七）：
 * - 使用系统 Edge（channel: msedge），无需下载浏览器二进制
 * - 默认连接 http://127.0.0.1:8001（本地后端）；可用 E2E_API_URL 覆盖
 * - 视觉回归：4 分辨率截图（Home / Requirement / Digital Twin / Evolution / Report）
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 120_000,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: process.env.E2E_WEB_URL ?? 'http://127.0.0.1:5173',
    channel: process.env.E2E_CHANNEL ?? 'msedge',
    headless: true,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1920, height: 1080 } },
    },
  ],
});
