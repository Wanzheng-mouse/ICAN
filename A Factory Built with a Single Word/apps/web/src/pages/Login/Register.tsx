import { useState } from 'react';
import { App, Button, Form, Input, Typography } from 'antd';
import {
  AppstoreFilled,
  ArrowLeftOutlined,
  BankOutlined,
  LockOutlined,
  MailOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { register as registerUser } from '@/api/modules';
import { getApiErrorMessage } from '@/api/errorMessage';
import { useAppStore } from '@/stores/useAppStore';
import './Login.css';

const { Title, Text } = Typography;

const PASSWORD_PATTERN = /^(?=.*[A-Za-z])(?=.*\d).{8,128}$/;

export default function RegisterPage() {
  const { message } = App.useApp();
  const [loading, setLoading] = useState(false);
  const login = useAppStore((s) => s.login);
  const navigate = useNavigate();

  const handleFinish = async (values: { loginName: string; name: string; email: string; department?: string; password: string; confirmPassword: string }) => {
    setLoading(true);
    try {
      const result = await registerUser({
        loginName: values.loginName.trim(),
        name: values.name.trim(),
        email: values.email.trim(),
        department: values.department?.trim() || '未设置',
        password: values.password,
      });
      login(result.user, result.token, true);
      message.success('注册成功，已为你进入工作台');
      navigate('/', { replace: true });
    } catch (error: unknown) {
      message.error(getApiErrorMessage(error, '注册失败，请检查填写信息后重试'));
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

      <div className="auth-stage auth-stage--register">
        <section className="auth-hero" aria-label="注册说明">
          <span className="auth-eyebrow">JOIN WORKSPACE</span>
          <h1 className="auth-hero-title">
            开启你的<br />
            <em>无人仓</em>规划工作台
          </h1>
          <p className="auth-hero-desc">
            创建专属账号后，你的项目、场景版本、仿真运行记录与进化报告都将安全持久化保存，并支持团队协作管理。
          </p>
        </section>

        <section className="auth-panel">
          <div className="auth-form-wrap">
            <div className="auth-login-mark"><AppstoreFilled /></div>
            <span className="auth-kicker">CREATE ACCOUNT</span>
            <Title level={2}>创建账号</Title>
            <Text>填写基本信息，立即进入一言造厂工作台</Text>

            <Form onFinish={handleFinish} layout="vertical" size="large" className="auth-form">
              <div className="auth-form-grid">
                <Form.Item label="登录账号" name="loginName" rules={[{ required: true, pattern: /^[a-zA-Z][a-zA-Z0-9_]{2,19}$/, message: '以字母开头，3-20位字母、数字或下划线' }]}>
                  <Input prefix={<UserOutlined />} placeholder="如 warehouse_01" autoComplete="username" />
                </Form.Item>
                <Form.Item label="姓名" name="name" rules={[{ required: true, whitespace: true, message: '请输入姓名' }]}>
                  <Input prefix={<UserOutlined />} placeholder="个人中心展示名称" autoComplete="name" />
                </Form.Item>
              </div>
              <Form.Item label="邮箱" name="email" rules={[{ required: true, type: 'email', message: '请输入有效邮箱' }]}>
                <Input prefix={<MailOutlined />} placeholder="name@company.com" autoComplete="email" />
              </Form.Item>
              <Form.Item label="部门（选填）" name="department">
                <Input prefix={<BankOutlined />} placeholder="所属部门" />
              </Form.Item>
              <div className="auth-form-grid">
                <Form.Item label="密码" name="password" rules={[
                  { required: true, message: '请输入密码' },
                  { pattern: PASSWORD_PATTERN, message: '8-128位，需含字母和数字' },
                ]}>
                  <Input.Password prefix={<LockOutlined />} placeholder="8位以上字母+数字" autoComplete="new-password" />
                </Form.Item>
                <Form.Item label="确认密码" name="confirmPassword" dependencies={['password']}
                  rules={[
                    { required: true, message: '请再次输入密码' },
                    ({ getFieldValue }) => ({ validator(_, v) { return !v || getFieldValue('password') === v ? Promise.resolve() : Promise.reject(new Error('两次密码不一致')); } }),
                  ]}>
                  <Input.Password prefix={<LockOutlined />} placeholder="再次输入密码" autoComplete="new-password" />
                </Form.Item>
              </div>
              <Form.Item style={{ marginBottom: 8 }}>
                <Button type="primary" htmlType="submit" loading={loading} block className="auth-submit">
                  创建账号并进入工作台
                </Button>
              </Form.Item>
            </Form>

            <div className="auth-switch">
              已有账号？<button type="button" onClick={() => navigate('/login')}><ArrowLeftOutlined /> 返回登录</button>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
