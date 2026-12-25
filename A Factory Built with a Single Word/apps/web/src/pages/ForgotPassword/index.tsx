import { useState } from 'react';
import { App, Button, Form, Input, Typography } from 'antd';
import {
  AppstoreFilled,
  ArrowLeftOutlined,
  CheckCircleFilled,
  KeyOutlined,
  LockOutlined,
  MailOutlined,
  SafetyOutlined,
} from '@ant-design/icons';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { directResetPassword, resetPassword } from '@/api/modules/authApi';
import { getApiErrorMessage } from '@/api/errorMessage';
import '../Login/Login.css';

const { Title, Text } = Typography;

const PASSWORD_PATTERN = /^(?=.*[A-Za-z])(?=.*\d).{8,128}$/;

export default function ForgotPasswordPage() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const urlToken = searchParams.get('token')?.trim() ?? '';

  const [done, setDone] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [directForm] = Form.useForm<{
    email: string;
    newPassword: string;
    confirmPassword: string;
  }>();
  const [tokenForm] = Form.useForm<{
    newPassword: string;
    confirmPassword: string;
  }>();

  const handleDirectReset = async (values: {
    email: string;
    newPassword: string;
    confirmPassword: string;
  }) => {
    setSubmitting(true);
    try {
      await directResetPassword({
        email: values.email.trim(),
        new_password: values.newPassword,
      });
      directForm.resetFields();
      setDone(true);
      message.success('密码重置成功，请使用新密码登录');
    } catch (error: unknown) {
      message.error(getApiErrorMessage(error, '重置失败，请确认注册邮箱是否存在'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleTokenReset = async (values: { newPassword: string; confirmPassword: string }) => {
    setSubmitting(true);
    try {
      await resetPassword({ token: urlToken, new_password: values.newPassword });
      tokenForm.resetFields();
      setSearchParams({}, { replace: true });
      setDone(true);
      message.success('密码重置成功，请使用新密码登录');
    } catch (error: unknown) {
      message.error(getApiErrorMessage(error, '重置失败，请确认重置链接是否有效或已过期'));
    } finally {
      setSubmitting(false);
    }
  };

  const maskedToken = urlToken.length > 14
    ? `${urlToken.slice(0, 6)}...${urlToken.slice(-6)}`
    : urlToken;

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
        <section className="auth-hero" aria-label="账号安全说明">
          <span className="auth-eyebrow">ACCOUNT RECOVERY</span>
          <h1 className="auth-hero-title">
            验证邮箱，<br />
            快速重返<em>无人仓</em>工作台
          </h1>
          <p className="auth-hero-desc">
            输入注册时使用的邮箱，系统确认账号存在后即可直接设置新密码。改密后历史登录会话会自动失效，保障账号安全。
          </p>
          <div className="auth-feature-list">
            <div className="auth-feature-card">
              <div className="auth-feature-dot"><MailOutlined /></div>
              <strong>邮箱定位</strong>
              <span>只需填写注册邮箱，无需记忆其他字段</span>
            </div>
            <div className="auth-feature-card">
              <div className="auth-feature-dot"><KeyOutlined /></div>
              <strong>一步完成</strong>
              <span>免收发邮件，提交新密码立即生效</span>
            </div>
            <div className="auth-feature-card">
              <div className="auth-feature-dot"><LockOutlined /></div>
              <strong>会话全吊销</strong>
              <span>改密后立即撤销旧 Token，需重新登录</span>
            </div>
          </div>
        </section>

        <section className="auth-panel">
          <div className="auth-form-wrap">
            {done ? (
              <>
                <div className="auth-done-icon"><CheckCircleFilled /></div>
                <span className="auth-kicker">COMPLETED</span>
                <Title level={2}>密码已重置</Title>
                <Text>新密码已生效，你可以立即重新登录工作台</Text>

                <div className="auth-status-box auth-status-box--success" role="status">
                  <strong><SafetyOutlined /> 安全提醒</strong>
                  <p>为保护账号安全，你此前在各设备上的登录凭据已全部失效，请使用新密码重新登录。</p>
                </div>

                <Button
                  type="primary"
                  size="large"
                  block
                  className="auth-submit"
                  onClick={() => navigate('/login', { replace: true })}
                >
                  前往登录
                </Button>
              </>
            ) : urlToken ? (
              <>
                <div className="auth-login-mark"><KeyOutlined /></div>
                <span className="auth-kicker">RESET PASSWORD</span>
                <Title level={2}>设置新密码</Title>
                <Text>已识别邮件重置链接，请设置新密码</Text>

                <Form
                  form={tokenForm}
                  onFinish={handleTokenReset}
                  layout="vertical"
                  size="large"
                  className="auth-form"
                >
                  <div className="auth-token-pill">
                    <span>重置凭据：<code>{maskedToken}</code></span>
                    <button
                      type="button"
                      className="auth-link"
                      onClick={() => setSearchParams({}, { replace: true })}
                    >
                      改为邮箱重置
                    </button>
                  </div>

                  <Form.Item
                    name="newPassword"
                    label="新密码"
                    rules={[
                      { required: true, message: '请输入新密码' },
                      { pattern: PASSWORD_PATTERN, message: '8-128 位，需同时包含字母和数字' },
                    ]}
                  >
                    <Input.Password
                      prefix={<LockOutlined />}
                      placeholder="8 位以上字母 + 数字"
                      autoComplete="new-password"
                      autoFocus
                    />
                  </Form.Item>

                  <Form.Item
                    name="confirmPassword"
                    label="确认新密码"
                    dependencies={['newPassword']}
                    rules={[
                      { required: true, message: '请再次输入新密码' },
                      ({ getFieldValue }) => ({
                        validator(_, value) {
                          return !value || getFieldValue('newPassword') === value
                            ? Promise.resolve()
                            : Promise.reject(new Error('两次输入的密码不一致'));
                        },
                      }),
                    ]}
                  >
                    <Input.Password
                      prefix={<LockOutlined />}
                      placeholder="再次输入新密码"
                      autoComplete="new-password"
                    />
                  </Form.Item>

                  <Form.Item style={{ marginBottom: 8 }}>
                    <Button
                      type="primary"
                      htmlType="submit"
                      loading={submitting}
                      block
                      className="auth-submit"
                    >
                      确认重置密码
                    </Button>
                  </Form.Item>
                </Form>
              </>
            ) : (
              <>
                <div className="auth-login-mark"><MailOutlined /></div>
                <span className="auth-kicker">QUICK RESET</span>
                <Title level={2}>重置密码</Title>
                <Text>输入注册邮箱并设置新密码</Text>

                <Form
                  form={directForm}
                  onFinish={handleDirectReset}
                  layout="vertical"
                  size="large"
                  className="auth-form"
                >
                  <Form.Item
                    name="email"
                    label="注册邮箱"
                    rules={[
                      { required: true, message: '请输入注册邮箱' },
                      { type: 'email', message: '邮箱格式不正确' },
                    ]}
                  >
                    <Input
                      prefix={<MailOutlined />}
                      placeholder="name@company.com"
                      autoComplete="email"
                      autoFocus
                    />
                  </Form.Item>

                  <Form.Item
                    name="newPassword"
                    label="新密码"
                    rules={[
                      { required: true, message: '请输入新密码' },
                      { pattern: PASSWORD_PATTERN, message: '8-128 位，需同时包含字母和数字' },
                    ]}
                  >
                    <Input.Password
                      prefix={<LockOutlined />}
                      placeholder="8 位以上字母 + 数字"
                      autoComplete="new-password"
                    />
                  </Form.Item>

                  <Form.Item
                    name="confirmPassword"
                    label="确认新密码"
                    dependencies={['newPassword']}
                    rules={[
                      { required: true, message: '请再次输入新密码' },
                      ({ getFieldValue }) => ({
                        validator(_, value) {
                          return !value || getFieldValue('newPassword') === value
                            ? Promise.resolve()
                            : Promise.reject(new Error('两次输入的密码不一致'));
                        },
                      }),
                    ]}
                  >
                    <Input.Password
                      prefix={<LockOutlined />}
                      placeholder="再次输入新密码"
                      autoComplete="new-password"
                    />
                  </Form.Item>

                  <Form.Item style={{ marginBottom: 8 }}>
                    <Button
                      type="primary"
                      htmlType="submit"
                      loading={submitting}
                      block
                      className="auth-submit"
                    >
                      确认重置密码
                    </Button>
                  </Form.Item>
                </Form>
              </>
            )}

            {!done && (
              <div className="auth-switch">
                想起密码了？
                <button type="button" onClick={() => navigate('/login')}>
                  <ArrowLeftOutlined /> 返回登录
                </button>
              </div>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
