import { useState } from 'react';
import { App, Button, Checkbox, Form, Input, Typography } from 'antd';
import {
  ArrowRightOutlined,
  AppstoreFilled,
  LockOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAppStore } from '@/stores/useAppStore';
import { login as loginUser } from '@/api/modules';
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
        <div className="auth-art-frame">
          <img
            src="/login-backdrop.jpg?v=2"
            alt=""
            className="auth-art-base"
            draggable={false}
          />
          {/* Rotating galaxy core + dual orbital energy rings anchored directly to the planet */}
          <div className="auth-planet-fx" aria-hidden="true">
            <div className="planet-galaxy-spin" />
            <div className="planet-core-pulse" />
            <div className="planet-ring planet-ring-outer" />
            <div className="planet-ring planet-ring-inner" />
            <div className="planet-satellite" />
          </div>
          {/* Alien bioluminescent aura, floating hologram orb & rising energy motes */}
          <div className="auth-alien-fx" aria-hidden="true">
            <div className="alien-aura" />
            <div className="alien-holo-ring" />
            <div className="alien-holo-orb" />
            <span className="alien-mote mote-1" />
            <span className="alien-mote mote-2" />
            <span className="alien-mote mote-3" />
            <span className="alien-mote mote-4" />
          </div>
        </div>
        <div className="auth-backdrop-veil" />
        <div className="auth-light-sweep" />
      </div>

      <div className="auth-stage auth-stage--login-left">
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
