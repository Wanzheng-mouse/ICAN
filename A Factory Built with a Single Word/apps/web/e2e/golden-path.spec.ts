import { test, expect, type Page } from '@playwright/test';

const API = process.env.E2E_API_URL ?? 'http://127.0.0.1:8001';
const WEB = process.env.E2E_WEB_URL ?? 'http://127.0.0.1:5173';
const PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? 'ican2026';

async function injectSession(page: Page, token: string, projectId: string) {
  // useAppStore 持久化键 ican-app v2：{ user, token, ... }
  await page.goto(`${WEB}/login`);
  await page.evaluate(
    ([t, pid]) => {
      const key = 'ican-app';
      const raw = localStorage.getItem(key);
      const store = raw ? JSON.parse(raw) : {};
      const state = store.state ?? {};
      const user = state.user ?? { id: 'e2e-admin', name: 'E2E Admin', role: 'admin', login_name: 'admin' };
      const next = {
        ...store,
        state: {
          ...state,
          user,
          token: t,
          remember: true,
          preferencesByUserId: state.preferencesByUserId ?? {},
          currentProjectId: pid,
          currentScenarioId: state.currentScenarioId ?? null,
          currentSimulationId: state.currentSimulationId ?? null,
          currentEvolutionId: state.currentEvolutionId ?? null,
          simulationConnectionState: state.simulationConnectionState ?? 'idle',
        },
        version: 2,
      };
      localStorage.setItem(key, JSON.stringify(next));
      localStorage.setItem('one-factory-active-project', JSON.stringify({ id: pid, name: 'E2E 项目' }));
    },
    [token, projectId] as [string, string],
  );
  await page.goto(`${WEB}/`);
  await page.waitForLoadState('networkidle');
}

test('Golden Path：一句话生成无人仓（浏览器真实点击）', async ({ page, request }) => {
  // 1. API 登录 + 创建项目（UI 登录定位不稳定，用官方 API + localStorage 注入）
  const login = await request.post(`${API}/api/v1/auth/login`, {
    data: { username: 'admin', password: PASSWORD },
  });
  expect(login.ok()).toBeTruthy();
  const token = (await login.json()).token;
  const project = await request.post(`${API}/api/v1/projects`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { name: `E2E-${Date.now()}` },
  });
  expect(project.ok()).toBeTruthy();
  const projectId = (await project.json()).id;
  await injectSession(page, token, projectId);

  // 2. 首页 → 需求工作台（一句话生成无人仓）
  await page.getByRole('button', { name: '一句话生成无人仓' }).click();
  await page.waitForURL(/\/requirement/);
  await expect(page.getByText('需求分析工作台')).toBeVisible({ timeout: 30_000 });

  // 3. 输入需求并分析（后端规则/Agnes 结构化分析）
  const textarea = page.locator('textarea').first();
  await textarea.fill('设计一个100×60米电商仓，日均5000单，9台AGV、3台机械臂，要求吞吐优先且避免拥堵。');
  await page.getByRole('button', { name: 'AI 分析需求' }).click();
  // 等待分析完成：AI 摘要出现"电商"行业标签（非输入框内容）
  await expect(page.locator('.ant-descriptions-item-content').getByText('电商').first()).toBeVisible({ timeout: 90_000 });

  // 4. 字段确认 → 审批并生成方案
  await page.getByRole('button', { name: /确认字段/ }).click();
  await expect(page.getByText(/需求版本生效|ACTIVE/).first()).toBeVisible({ timeout: 30_000 });
  await page.getByRole('button', { name: /审批并生成仓库方案/ }).click();
  await expect(page.getByText(/方案已生成并通过校验/).first()).toBeVisible({ timeout: 90_000 });

  // 5. 视觉回归：需求工作台截图
  await page.screenshot({ path: 'e2e-artifacts/requirement-1920.png', fullPage: true });
});
