import { useState } from 'react';
import { App, Button, Checkbox, Form, Input, Typography } from 'antd';
import {
  ArrowRightOutlined,
  AppstoreFilled,
  ExperimentOutlined,
  LineChartOutlined,
  LockOutlined,
  ThunderboltOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAppStore } from '@/stores/useAppStore';
import { DEMO_ACCOUNT_HINT, login as loginUser } from '@/api/modules';
import { getApiErrorMessage } from '@/api/errorMessage';
import './Login.css';

const { Text, Title } = Typography;

export default function LoginPage() {
  const { message } = App.useApp();
  const [loading, setLoading] = useState(false);
  const login = useAppStore((state) => state.login);
  const preferencesByUserId = useAppStore((state) => state.preferencesByUserId);
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string })?.from;
  const [form] = Form.useForm();

  const handleFinish = async (values: { username: string; password: string; remember: boolean }) => {
    setLoading(true);
    try {
      const result = await loginUser(values);
      const defaultPage = result.user.preferences?.defaultPage
        ?? preferencesByUserId[result.user.id]?.defaultPage
        ?? '/';
      login(result.user, result.token, values.remember);
      message.success(`欢迎回来，${result.user.name}`);
      navigate(from ?? defaultPage, { replace: true });
    } catch (error: unknown) {
      const fallback = '登录失败，请确认账号密码及后端服务状态后重试';
      message.error(getApiErrorMessage(error, fallback));
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-ambient" aria-hidden="true">
        <div className="ambient-ring ambient-ring-one" />
        <div className="ambient-ring ambient-ring-two" />
        <div className="ambient-orb ambient-orb-one" />
        <div className="ambient-orb ambient-orb-two" />
      </div>

      <header className="auth-topbar">
        <div className="auth-brand">
          <span className="auth-brand-icon"><AppstoreFilled /></span>
          <div>
            <span>一言造厂</span>
            <span className="auth-brand-sub">AI 无人仓生成与进化平台</span>
          </div>
        </div>
        <div className="auth-environment"><span /> SIMULATION ONLINE</div>
      </header>

      <div className="auth-stage">
        <section className="auth-hero" aria-label="平台介绍">
          <span className="auth-eyebrow">ICAN · SMART WAREHOUSE</span>
          <h1 className="auth-hero-title">
            一句话构想，<br />
            生成<em>可运行</em>的无人仓
          </h1>
          <p className="auth-hero-desc">
            从自然语言需求解析、三维数字孪生布局，到多智能体调度仿真与策略进化，一站式完成仓储决策闭环。
          </p>
          <div className="auth-feature-list">
            <div className="auth-feature-card">
              <div className="auth-feature-dot"><ThunderboltOutlined /></div>
              <strong>智能方案生成</strong>
              <span>解析业务目标，自动推荐均衡与峰值方案</span>
            </div>
            <div className="auth-feature-card">
              <div className="auth-feature-dot"><ExperimentOutlined /></div>
              <strong>实时孪生仿真</strong>
              <span>AGV、机械臂与工位协同状态可视化追踪</span>
            </div>
            <div className="auth-feature-card">
              <div className="auth-feature-dot"><LineChartOutlined /></div>
              <strong>闭环策略进化</strong>
              <span>定位瓶颈指标，多目标寻优并沉淀报告</span>
            </div>
          </div>
        </section>

        <section className="auth-panel">
          <div className="auth-form-wrap">
            <div className="auth-login-mark"><AppstoreFilled /></div>
            <span className="auth-kicker">SECURE ACCESS</span>
            <Title level={2}>欢迎回来</Title>
            <Text>登录一言造厂，继续你的无人仓决策项目</Text>

            <Form form={form} onFinish={handleFinish} initialValues={{ remember: false }} layout="vertical" size="large" className="auth-form">
              <Form.Item label="账号或邮箱" name="username" rules={[{ required: true, message: '请输入账号或邮箱' }]}>
                <Input prefix={<UserOutlined />} placeholder="请输入账号或邮箱" autoFocus autoComplete="username" />
              </Form.Item>
              <Form.Item label="密码" name="password" rules={[{ required: true, message: '请输入密码' }]}>
                <Input.Password prefix={<LockOutlined />} placeholder="请输入密码" autoComplete="current-password" />
              </Form.Item>
              <div className="auth-form-row">
                <Form.Item name="remember" valuePropName="checked" noStyle><Checkbox>记住我</Checkbox></Form.Item>
                <button type="button" className="auth-link" onClick={() => navigate('/forgot-password')}>忘记密码？</button>
              </div>
              <Button type="primary" htmlType="submit" loading={loading} block className="auth-submit">
                进入工作台 <ArrowRightOutlined />
              </Button>
            </Form>

            {DEMO_ACCOUNT_HINT.password ? (
              <div className="auth-demo">
                <span>演示账号：</span>
                <button type="button" onClick={() => form.setFieldsValue(DEMO_ACCOUNT_HINT)}>
                  {DEMO_ACCOUNT_HINT.username} / {DEMO_ACCOUNT_HINT.password}
                </button>
              </div>
            ) : null}
            <div className="auth-switch">
              还没有账号？
              <button type="button" onClick={() => navigate('/register')}>立即创建账号</button>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
