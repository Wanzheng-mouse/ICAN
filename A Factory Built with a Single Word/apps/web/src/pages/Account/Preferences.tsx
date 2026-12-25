import { useState } from 'react';
import { App, Select, Space, Switch, Tag, Typography } from 'antd';
import { useAppStore } from '@/stores/useAppStore';
import { updateMyProfile } from '@/api/modules/authApi';
import { getApiErrorMessage } from '@/api/errorMessage';
import { SectionCard } from '@/components';
import './Account.css';

const { Text } = Typography;

const DEFAULT_PAGE_LABELS: Record<string, string> = {
  '/': '首页',
  '/projects': '项目中心',
  '/simulation': '仿真空间',
  '/report': '运行报告',
  '/resource': '资源中心',
};

const THEME_LABELS: Record<string, string> = {
  light: '浅色主题',
  dark: '深色主题',
  system: '跟随系统',
};

export default function PreferencesPage() {
  const { message } = App.useApp();
  const user = useAppStore((s) => s.user);
  const updatePrefs = useAppStore((s) => s.updatePreferences);
  const setUser = useAppStore((s) => s.setUser);
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const prefs = user?.preferences;

  const set = async (key: keyof NonNullable<typeof prefs>, value: boolean | string) => {
    if (!prefs) return;
    const prevValue = prefs[key];
    updatePrefs({ [key]: value });
    setSavingKey(key);
    try {
      const updated = await updateMyProfile({ preferences: { [key]: value } });
      setUser(updated);
      if (key.startsWith('notify')) {
        message.success(`通知${value ? '已开启' : '已关闭'}`);
      } else if (key === 'defaultPage') {
        message.success(`默认首页已设置为 ${DEFAULT_PAGE_LABELS[String(value)] ?? String(value)}`);
      } else if (key === 'theme') {
        message.success(`界面主题已切换为${THEME_LABELS[String(value)] ?? String(value)}`);
      }
    } catch (error) {
      updatePrefs({ [key]: prevValue });
      message.error(getApiErrorMessage(error, '偏好设置保存失败，请稍后重试'));
    } finally {
      setSavingKey(null);
    }
  };

  if (!prefs) return null;

  return (
    <div className="account-page">
      <Space direction="vertical" size={16} style={{ width: '100%' }}>
        <SectionCard title="界面偏好">
          <div className="pref-list">
            <div className="pref-row">
              <div><Text strong>默认首页</Text><div className="pref-desc">登录后默认跳转的页面</div></div>
              <Select value={prefs.defaultPage} disabled={savingKey === 'defaultPage'} onChange={(value) => void set('defaultPage', value)} className="pref-control"
                options={Object.entries(DEFAULT_PAGE_LABELS).map(([value, label]) => ({ value, label }))} />
            </div>
            <div className="pref-row">
              <div><Text strong>数据环境</Text><div className="pref-desc">数据源由部署环境统一配置，个人账号不能切换真实与演示数据</div></div>
              <Tag color={prefs.demoMode ? 'orange' : 'green'}>{prefs.demoMode ? '演示环境' : '真实数据'}</Tag>
            </div>
            <div className="pref-row">
              <div><Text strong>界面主题</Text><div className="pref-desc">选择浅色、深色或自动跟随操作系统</div></div>
              <Select value={prefs.theme} disabled={savingKey === 'theme'} onChange={(value) => void set('theme', value)} className="pref-control"
                options={Object.entries(THEME_LABELS).map(([value, label]) => ({ value, label }))} />
            </div>
          </div>
        </SectionCard>

        <SectionCard title="通知偏好">
          <div className="pref-list">
            <div className="pref-row">
              <div><Text strong>仿真告警</Text><div className="pref-desc">异常注入、AGV 告警、拥堵通知</div></div>
              <Switch checked={prefs.notifyAlert} loading={savingKey === 'notifyAlert'} onChange={(value) => void set('notifyAlert', value)} />
            </div>
            <div className="pref-row">
              <div><Text strong>任务完成</Text><div className="pref-desc">项目创建完成、仿真运行结束</div></div>
              <Switch checked={prefs.notifyTask} loading={savingKey === 'notifyTask'} onChange={(value) => void set('notifyTask', value)} />
            </div>
            <div className="pref-row">
              <div><Text strong>报告生成</Text><div className="pref-desc">运行报告、进化报告和导出任务完成提醒</div></div>
              <Switch checked={prefs.notifyReport ?? true} loading={savingKey === 'notifyReport'} onChange={(value) => void set('notifyReport', value)} />
            </div>
            <div className="pref-row">
              <div><Text strong>系统公告</Text><div className="pref-desc">平台更新、维护通知、版本发布</div></div>
              <Switch checked={prefs.notifySystem} loading={savingKey === 'notifySystem'} onChange={(value) => void set('notifySystem', value)} />
            </div>
          </div>
        </SectionCard>
      </Space>
    </div>
  );
}
