import { App, Button, Card, Form, Input, Tag } from 'antd';
import { ClockCircleOutlined, LockOutlined, SafetyCertificateOutlined } from '@ant-design/icons';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAppStore } from '@/stores/useAppStore';
import { useNotificationStore } from '@/stores/useNotificationStore';
import { useProjectStore } from '@/stores/useProjectStore';
import { queryClient } from '@/api/queryClient';
import { changePassword } from '@/api/modules';
import { getApiErrorMessage } from '@/api/errorMessage';
import { SectionCard } from '@/components';
import './Account.css';

const PASSWORD_PATTERN = /^(?=.*[A-Za-z])(?=.*\d).{8,128}$/;

export default function SettingsPage() {
  const { message, modal } = App.useApp();
  const user = useAppStore((s) => s.user);
  const logout = useAppStore((s) => s.logout);
  const clearActiveProject = useProjectStore((s) => s.clearActiveProject);
  const setNotifItems = useNotificationStore((s) => s.setItems);
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();

  const handleFinish = async (values: { oldPassword: string; newPassword: string }) => {
    if (!user) return;
    setLoading(true);
    try {
      await changePassword({ old_password: values.oldPassword, new_password: values.newPassword });
      form.resetFields();
      modal.success({
        title: '密码修改成功',
        content: '为保障账号安全，现有登录凭据已失效，请使用新密码重新登录。',
        okText: '重新登录',
        maskClosable: false,
        keyboard: false,
        closable: false,
        onOk: () => {
          logout();
          clearActiveProject();
          setNotifItems([]);
          queryClient.clear();
          navigate('/login', { replace: true });
        },
      });
    } catch (err: unknown) {
      message.error(getApiErrorMessage(err, '修改失败，请检查原密码和新密码格式'));
    } finally {
      setLoading(false);
    }
  };

  if (!user) return null;

  return (
    <div className="account-content-inner">
      <div className="account-info-panel">
        <Card className="info-card" size="small">
          <div className="info-card-header">
            <SafetyCertificateOutlined style={{ fontSize: 32, color: '#2b6fff', background: '#eff6ff', borderRadius: 8, padding: 10 }} />
            <div>
              <h2 className="account-name">账号安全</h2>
              <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap', marginTop: 4 }}>
                <Tag icon={<LockOutlined />} color="blue">密码强度：中</Tag>
                <Tag color="default">最近修改：第 1 周</Tag>
              </div>
            </div>
          </div>
          <div className="info-meta">
            <div className="info-meta-item">
              <ClockCircleOutlined />
              <span>建议每 90 天更换一次密码</span>
            </div>
          </div>
        </Card>
      </div>

      <SectionCard title="修改密码">
        <Form form={form} onFinish={handleFinish} layout="vertical" style={{ maxWidth: 420 }}>
          <Form.Item name="oldPassword" label="原密码" rules={[{ required: true, message: '请输入原密码' }]}>
            <Input.Password prefix={<LockOutlined />} placeholder="原密码" autoComplete="current-password" />
          </Form.Item>
          <Form.Item name="newPassword" label="新密码" rules={[
            { required: true, message: '请输入新密码' },
            { pattern: PASSWORD_PATTERN, message: '新密码需为 8-128 位，且同时包含字母和数字' },
          ]}>
            <Input.Password prefix={<LockOutlined />} placeholder="至少 8 位，需包含字母和数字" autoComplete="new-password" />
          </Form.Item>
          <Form.Item name="confirmPassword" label="确认新密码" dependencies={['newPassword']}
            rules={[{ required: true, message: '请再次输入新密码' }, ({ getFieldValue }) => ({ validator(_, v) { return !v || getFieldValue('newPassword') === v ? Promise.resolve() : Promise.reject(new Error('两次密码不一致')); } })]}>
            <Input.Password prefix={<LockOutlined />} placeholder="再次输入新密码" autoComplete="new-password" />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading} danger>修改密码</Button>
          </Form.Item>
        </Form>
      </SectionCard>
    </div>
  );
}
