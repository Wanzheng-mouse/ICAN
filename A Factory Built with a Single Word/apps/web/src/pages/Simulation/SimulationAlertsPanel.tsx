import { useEffect, useMemo, useState } from 'react';
import {
  AlertOutlined,
  BellOutlined,
  CheckCircleOutlined,
  EnvironmentOutlined,
  InfoCircleOutlined,
  ReloadOutlined,
  SaveOutlined,
  StopOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import {
  App,
  Button,
  Card,
  Empty,
  Input,
  InputNumber,
  Popconfirm,
  Segmented,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Tooltip,
} from 'antd';
import { useNavigate } from 'react-router-dom';
import type { SimulationEvent } from '@ican/contracts';
import { useProjectStore } from '@/stores/useProjectStore';
import { useAlertAction, useProjectAlerts, type AlertDTO } from '@/api/modules/businessApi';
import { InlineEditable } from '@/components/EditableFieldList';
import { ALERT_ROW_FIELDS } from './editableFieldConfigs';

type SeverityFilter = 'all' | 'error' | 'warn' | 'info';
type AlertStatusFilter = 'ALL' | 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED' | 'IGNORED';

interface AlertPrefsState {
  severityFilter: SeverityFilter;
  muteMinutes: number;
  mutedUntil: number | null;
  dutyUser: string;
  dutyNote: string;
}

const DEFAULT_PREFS: AlertPrefsState = {
  severityFilter: 'all',
  muteMinutes: 15,
  mutedUntil: null,
  dutyUser: '',
  dutyNote: '',
};

const LEVEL_COLORS: Record<string, string> = {
  info: 'default',
  warn: 'orange',
  warning: 'orange',
  error: 'red',
  critical: 'magenta',
};

const LEVEL_LABELS: Record<string, string> = {
  info: '提示',
  warn: '警告',
  warning: '警告',
  error: '错误',
  critical: '严重',
};

const STATUS_COLORS: Record<string, string> = {
  OPEN: 'red',
  ACKNOWLEDGED: 'gold',
  RESOLVED: 'green',
  IGNORED: 'default',
};

const STATUS_LABELS: Record<string, string> = {
  OPEN: '开放',
  ACKNOWLEDGED: '已确认',
  RESOLVED: '已解决',
  IGNORED: '已忽略',
};

function readPrefs(storageKey: string): AlertPrefsState {
  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return DEFAULT_PREFS;
    const parsed = JSON.parse(raw) as Partial<AlertPrefsState>;
    const sev = parsed.severityFilter;
    const validSev: SeverityFilter =
      sev === 'error' || sev === 'warn' || sev === 'info' || sev === 'all' ? sev : 'all';
    return {
      severityFilter: validSev,
      muteMinutes: typeof parsed.muteMinutes === 'number' ? Math.max(0, Math.min(60, parsed.muteMinutes)) : 15,
      mutedUntil: typeof parsed.mutedUntil === 'number' && parsed.mutedUntil > Date.now() ? parsed.mutedUntil : null,
      dutyUser: typeof parsed.dutyUser === 'string' ? parsed.dutyUser : '',
      dutyNote: typeof parsed.dutyNote === 'string' ? parsed.dutyNote : '',
    };
  } catch {
    return DEFAULT_PREFS;
  }
}

function writePrefs(storageKey: string, next: AlertPrefsState) {
  try {
    window.localStorage.setItem(storageKey, JSON.stringify(next));
  } catch {
    // ignore storage quota failures
  }
}

function formatRemaining(ms: number): string {
  const totalSec = Math.max(0, Math.ceil(ms / 1000));
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export interface SimulationAlertsPanelProps {
  simulationId: string;
  status: 'idle' | 'running' | 'paused' | 'completed' | 'stopped' | 'error' | 'injected';
  events: SimulationEvent[];
  canControl: boolean;
  onInject: () => void;
}

export function SimulationAlertsPanel({
  status,
  events,
  canControl,
  onInject,
}: SimulationAlertsPanelProps) {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  const storageKey = `simulation::alerts::prefs::${activeProjectId ?? 'global'}`;

  const [prefs, setPrefs] = useState<AlertPrefsState>(() => readPrefs(storageKey));
  const [dutyUserDraft, setDutyUserDraft] = useState(prefs.dutyUser);
  const [dutyNoteDraft, setDutyNoteDraft] = useState(prefs.dutyNote);
  const [muteMinutesDraft, setMuteMinutesDraft] = useState(prefs.muteMinutes);
  const [statusFilter, setStatusFilter] = useState<AlertStatusFilter>('ALL');
  const [keyword, setKeyword] = useState('');
  const [activeTab, setActiveTab] = useState<'project' | 'events'>('project');
  const [nowMs, setNowMs] = useState(() => Date.now());

  // Re-load preferences when switching projects
  useEffect(() => {
    const loaded = readPrefs(storageKey);
    setPrefs(loaded);
    setDutyUserDraft(loaded.dutyUser);
    setDutyNoteDraft(loaded.dutyNote);
    setMuteMinutesDraft(loaded.muteMinutes);
  }, [storageKey]);

  // Countdown tick when muted
  const muteRemainingMs = prefs.mutedUntil ? Math.max(0, prefs.mutedUntil - nowMs) : 0;
  const isMuted = muteRemainingMs > 0;

  useEffect(() => {
    if (!prefs.mutedUntil) return;
    const timer = window.setInterval(() => {
      const current = Date.now();
      setNowMs(current);
      if (prefs.mutedUntil && current >= prefs.mutedUntil) {
        setPrefs((prev) => {
          const cleared = { ...prev, mutedUntil: null };
          writePrefs(storageKey, cleared);
          return cleared;
        });
        message.info('告警静默期已结束，已恢复提醒。');
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [prefs.mutedUntil, storageKey, message]);

  // Real backend alerts for the active project
  const backendLevelParam =
    prefs.severityFilter === 'all'
      ? undefined
      : prefs.severityFilter === 'warn'
        ? 'warning'
        : prefs.severityFilter;

  const projectAlertsQuery = useProjectAlerts(activeProjectId, {
    page: 1,
    pageSize: 100,
    status: statusFilter === 'ALL' ? undefined : statusFilter,
    level: backendLevelParam,
  });

  // Separate unfiltered summary query so KPI numbers stay accurate regardless of tab/status filter
  const summaryAlertsQuery = useProjectAlerts(activeProjectId, {
    page: 1,
    pageSize: 100,
  });

  const alertAction = useAlertAction(activeProjectId);

  const projectAlerts = projectAlertsQuery.data?.items ?? [];
  const summaryAlerts = summaryAlertsQuery.data?.items ?? [];

  const filteredProjectAlerts = useMemo(() => {
    const q = keyword.trim().toLowerCase();
    if (!q) return projectAlerts;
    return projectAlerts.filter((a) =>
      [a.alert_type, a.source_id, a.message, a.level, a.status]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(q)),
    );
  }, [projectAlerts, keyword]);

  const filteredEvents = useMemo(() => {
    const q = keyword.trim().toLowerCase();
    return events.filter((e) => {
      if (prefs.severityFilter !== 'all' && e.level !== prefs.severityFilter) {
        return false;
      }
      if (!q) return true;
      return [e.source, e.message, e.level, e.time]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(q));
    });
  }, [events, prefs.severityFilter, keyword]);

  // Real KPI counts
  const openCount = useMemo(
    () => summaryAlerts.filter((a) => a.status === 'OPEN').length,
    [summaryAlerts],
  );
  const ackCount = useMemo(
    () => summaryAlerts.filter((a) => a.status === 'ACKNOWLEDGED').length,
    [summaryAlerts],
  );
  const errorCount = useMemo(
    () =>
      summaryAlerts.filter((a) => a.level === 'error' || a.level === 'critical').length +
      events.filter((e) => e.level === 'error').length,
    [summaryAlerts, events],
  );
  const warnCount = useMemo(
    () =>
      summaryAlerts.filter((a) => a.level === 'warning' || a.level === 'warn').length +
      events.filter((e) => e.level === 'warn').length,
    [summaryAlerts, events],
  );

  // Switch default tab smoothly if project has no alerts but live events exist
  useEffect(() => {
    if (
      summaryAlertsQuery.isSuccess &&
      summaryAlerts.length === 0 &&
      events.length > 0 &&
      activeTab === 'project'
    ) {
      setActiveTab('events');
    }
  }, [summaryAlertsQuery.isSuccess, summaryAlerts.length, events.length, activeTab]);

  const updatePrefs = (patch: Partial<AlertPrefsState>, toast?: string) => {
    setPrefs((prev) => {
      const next = { ...prev, ...patch };
      writePrefs(storageKey, next);
      return next;
    });
    if (toast) message.success(toast);
  };

  const handleSaveDuty = () => {
    updatePrefs(
      {
        dutyUser: dutyUserDraft.trim(),
        dutyNote: dutyNoteDraft.trim(),
        muteMinutes: muteMinutesDraft,
      },
      '已保存值班与告警偏好',
    );
  };

  const handleToggleMute = () => {
    if (isMuted) {
      updatePrefs({ mutedUntil: null }, '已解除告警静默');
      return;
    }
    const mins = Math.max(1, Math.min(60, muteMinutesDraft || 15));
    setNowMs(Date.now());
    updatePrefs(
      { muteMinutes: mins, mutedUntil: Date.now() + mins * 60 * 1000 },
      `已开启静默 ${mins} 分钟`,
    );
  };

  const handleResetPrefs = () => {
    setPrefs(DEFAULT_PREFS);
    setDutyUserDraft(DEFAULT_PREFS.dutyUser);
    setDutyNoteDraft(DEFAULT_PREFS.dutyNote);
    setMuteMinutesDraft(DEFAULT_PREFS.muteMinutes);
    writePrefs(storageKey, DEFAULT_PREFS);
    message.info('已恢复默认偏好');
  };

  const act = (alert: AlertDTO, action: 'ack' | 'resolve' | 'ignore') => {
    void alertAction
      .mutateAsync({ alertId: alert.id, action })
      .then(() => {
        message.success(`告警已${action === 'ack' ? '确认' : action === 'resolve' ? '解决' : '忽略'}`);
        void projectAlertsQuery.refetch();
        void summaryAlertsQuery.refetch();
      })
      .catch((e: Error) => message.error(e.message));
  };

  const locateTwin = (alert: AlertDTO) => {
    const entity = alert.source_id;
    navigate(
      `/simulation?projectId=${encodeURIComponent(activeProjectId ?? '')}` +
        (entity ? `&focusEntity=${encodeURIComponent(entity)}` : '') +
        `&alert=${encodeURIComponent(alert.id)}`,
    );
  };

  const runningForInject = status === 'running' && canControl;
  const injectTooltip = !canControl
    ? '当前账号无控制权限'
    : status === 'running'
      ? '向当前运行的仿真中注入可控异常（如道路拥堵、低电量、设备故障）'
      : status === 'completed'
        ? '当前运行已完成，点击右上角「开始」重新运行后可注入异常'
        : '请先点击右上角「开始」启动仿真后再注入异常';

  const projectAlertColumns = [
    {
      title: '时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 162,
      render: (v?: string | null) => (v ? new Date(v).toLocaleString() : '—'),
    },
    {
      title: '级别',
      dataIndex: 'level',
      key: 'level',
      width: 82,
      render: (v: string) => (
        <Tag color={LEVEL_COLORS[v] ?? 'default'}>{LEVEL_LABELS[v] ?? v}</Tag>
      ),
    },
    {
      title: '类型',
      dataIndex: 'alert_type',
      key: 'alert_type',
      width: 140,
      render: (v: string) => <b>{v}</b>,
    },
    {
      title: '来源',
      dataIndex: 'source_id',
      key: 'source_id',
      width: 112,
      render: (v?: string | null) => v || '系统',
    },
    {
      title: '消息',
      dataIndex: 'message',
      key: 'message',
      ellipsis: true,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 90,
      render: (v: string) => (
        <Tag color={STATUS_COLORS[v] ?? 'default'}>{STATUS_LABELS[v] ?? v}</Tag>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 248,
      fixed: 'right' as const,
      render: (_: unknown, row: AlertDTO) => (
        <Space size={4}>
          {row.status === 'OPEN' && (
            <Button
              size="small"
              icon={<CheckCircleOutlined />}
              loading={alertAction.isPending}
              onClick={() => act(row, 'ack')}
            >
              确认
            </Button>
          )}
          {row.status !== 'RESOLVED' && row.status !== 'IGNORED' && (
            <Button
              size="small"
              type="primary"
              icon={<CheckCircleOutlined />}
              loading={alertAction.isPending}
              onClick={() => act(row, 'resolve')}
            >
              解决
            </Button>
          )}
          {row.status !== 'IGNORED' && (
            <Popconfirm title="忽略该告警？" onConfirm={() => act(row, 'ignore')}>
              <Button size="small" icon={<StopOutlined />} loading={alertAction.isPending}>
                忽略
              </Button>
            </Popconfirm>
          )}
          <Button size="small" icon={<EnvironmentOutlined />} onClick={() => locateTwin(row)}>
            定位
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div className="runtime-stack">
      {/* KPI Overview */}
      <div className="alerts-kpi-strip">
        <div className="alerts-kpi-card is-danger">
          <span className="alerts-kpi-label">开放告警</span>
          <b className="alerts-kpi-value">{openCount}</b>
          <small>待确认 / 待处理</small>
        </div>
        <div className="alerts-kpi-card is-warn">
          <span className="alerts-kpi-label">已确认</span>
          <b className="alerts-kpi-value">{ackCount}</b>
          <small>已接手跟进</small>
        </div>
        <div className="alerts-kpi-card is-error">
          <span className="alerts-kpi-label">错误 / 严重</span>
          <b className="alerts-kpi-value">{errorCount}</b>
          <small>项目告警与当前运行</small>
        </div>
        <div className="alerts-kpi-card is-amber">
          <span className="alerts-kpi-label">警告事件</span>
          <b className="alerts-kpi-value">{warnCount}</b>
          <small>拥堵 / 低电量等提醒</small>
        </div>
        <div className="alerts-kpi-card is-neutral">
          <span className="alerts-kpi-label">本次运行事件</span>
          <b className="alerts-kpi-value">{events.length}</b>
          <small>{isMuted ? `静默中 · ${formatRemaining(muteRemainingMs)}` : '实时流记录'}</small>
        </div>
      </div>

      {/* Warm Preferences & Duty Handover Panel */}
      <Card
        className="alerts-prefs-card"
        title={
          <div className="alerts-prefs-head">
            <span className="alerts-prefs-eyebrow">ALERT PREFERENCES</span>
            <span className="alerts-prefs-title">告警过滤与值班偏好</span>
          </div>
        }
        extra={
          <Space size={8}>
            {isMuted && (
              <Tag color="gold" icon={<BellOutlined />}>
                静默中 · {formatRemaining(muteRemainingMs)}
              </Tag>
            )}
            <Button size="small" onClick={handleResetPrefs}>
              恢复默认
            </Button>
            <Button size="small" type="primary" icon={<SaveOutlined />} onClick={handleSaveDuty}>
              保存值班信息
            </Button>
          </Space>
        }
      >
        <div className="alerts-prefs-grid">
          <div className="alerts-pref-item">
            <label className="alerts-pref-label">严重度过滤（实时生效）</label>
            <Segmented
              block
              value={prefs.severityFilter}
              onChange={(val) => updatePrefs({ severityFilter: val as SeverityFilter })}
              options={[
                { label: '全部', value: 'all' },
                { label: '仅错误', value: 'error' },
                { label: '仅警告', value: 'warn' },
                { label: '仅提示', value: 'info' },
              ]}
            />
          </div>

          <div className="alerts-pref-item">
            <label className="alerts-pref-label">静默时长（分钟）</label>
            <Space.Compact style={{ width: '100%' }}>
              <InputNumber
                min={1}
                max={60}
                value={muteMinutesDraft}
                onChange={(v) => setMuteMinutesDraft(typeof v === 'number' ? v : 15)}
                style={{ flex: 1 }}
                addonAfter="分钟"
              />
              <Button
                type={isMuted ? 'default' : 'primary'}
                danger={isMuted}
                onClick={handleToggleMute}
              >
                {isMuted ? '解除静默' : '开启静默'}
              </Button>
            </Space.Compact>
          </div>

          <div className="alerts-pref-item">
            <label className="alerts-pref-label">当前值班</label>
            <Input
              value={dutyUserDraft}
              onChange={(e) => setDutyUserDraft(e.target.value)}
              onPressEnter={handleSaveDuty}
              placeholder="输入当前值班人员姓名"
              maxLength={40}
              allowClear
            />
          </div>

          <div className="alerts-pref-item is-full">
            <label className="alerts-pref-label">值班交接备注</label>
            <Input.TextArea
              value={dutyNoteDraft}
              onChange={(e) => setDutyNoteDraft(e.target.value)}
              placeholder="记录交接事项、已处理的拥堵节点或需关注的设备…"
              rows={2}
              maxLength={500}
              showCount
            />
          </div>
        </div>
      </Card>

      {/* Main Records Card */}
      <Card
        className="alerts-records-card"
        title="异常与告警记录"
        extra={
          <Space size={8} wrap>
            <Input.Search
              allowClear
              placeholder="搜索来源、类型或消息…"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              style={{ width: 220 }}
            />
            <Button
              icon={<ReloadOutlined />}
              loading={projectAlertsQuery.isFetching}
              onClick={() => {
                void projectAlertsQuery.refetch();
                void summaryAlertsQuery.refetch();
              }}
            >
              刷新
            </Button>
            <Tooltip title={injectTooltip}>
              <Button
                danger
                icon={<AlertOutlined />}
                disabled={!runningForInject}
                onClick={onInject}
              >
                注入异常
              </Button>
            </Tooltip>
          </Space>
        }
      >
        <Tabs
          activeKey={activeTab}
          onChange={(k) => setActiveTab(k as 'project' | 'events')}
          tabBarExtraContent={
            activeTab === 'project' ? (
              <Select
                size="small"
                style={{ width: 136 }}
                value={statusFilter}
                onChange={(v) => setStatusFilter(v)}
                options={[
                  { value: 'ALL', label: '状态：全部' },
                  { value: 'OPEN', label: '开放 (OPEN)' },
                  { value: 'ACKNOWLEDGED', label: '已确认' },
                  { value: 'RESOLVED', label: '已解决' },
                  { value: 'IGNORED', label: '已忽略' },
                ]}
              />
            ) : (
              <Tag color="default">当前过滤：{prefs.severityFilter === 'all' ? '全部' : LEVEL_LABELS[prefs.severityFilter]}</Tag>
            )
          }
          items={[
            {
              key: 'project',
              label: (
                <Space size={6}>
                  <WarningOutlined />
                  <span>项目告警</span>
                  <Tag style={{ margin: 0 }} color={openCount > 0 ? 'red' : 'default'}>
                    {filteredProjectAlerts.length}
                  </Tag>
                </Space>
              ),
              children: activeProjectId ? (
                <Table
                  rowKey="id"
                  size="middle"
                  scroll={{ x: 860 }}
                  loading={projectAlertsQuery.isLoading}
                  dataSource={filteredProjectAlerts}
                  columns={projectAlertColumns}
                  pagination={{ pageSize: 10, hideOnSinglePage: true, showTotal: (t) => `共 ${t} 条` }}
                  locale={{
                    emptyText: (
                      <Empty
                        image={Empty.PRESENTED_IMAGE_SIMPLE}
                        description={
                          prefs.severityFilter !== 'all' || statusFilter !== 'ALL' || keyword
                            ? '当前筛选条件下没有匹配的项目告警'
                            : '当前项目暂无持久化告警（运行仿真发生异常时会自动记录）'
                        }
                      >
                        {(prefs.severityFilter !== 'all' || statusFilter !== 'ALL' || keyword) && (
                          <Button
                            size="small"
                            onClick={() => {
                              setStatusFilter('ALL');
                              setKeyword('');
                              updatePrefs({ severityFilter: 'all' });
                            }}
                          >
                            清空筛选
                          </Button>
                        )}
                      </Empty>
                    ),
                  }}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="请先选择项目以查看项目告警" />
              ),
            },
            {
              key: 'events',
              label: (
                <Space size={6}>
                  <InfoCircleOutlined />
                  <span>本次运行事件</span>
                  <Tag style={{ margin: 0 }}>{filteredEvents.length}</Tag>
                </Space>
              ),
              children: filteredEvents.length ? (
                <div className="alerts-event-list">
                  {filteredEvents.map((event) => (
                    <div className={`alert-record level-${event.level}`} key={event.id}>
                      <span className={`alert-severity ${event.level}`} />
                      <time>{event.time}</time>
                      <div>
                        <b>{event.source || (event.level === 'error' ? '错误' : event.level === 'warn' ? '告警' : '系统')}</b>
                        <p>{event.message}</p>
                      </div>
                      <div className="runtime-alert-actions">
                        <Tag color={LEVEL_COLORS[event.level] ?? 'default'}>
                          {LEVEL_LABELS[event.level] ?? event.level}
                        </Tag>
                        <InlineEditable
                          storageKey="simulation::alerts::row"
                          rowId={event.id}
                          fieldKey="severity_override"
                          type="select"
                          options={ALERT_ROW_FIELDS.fields[0].options}
                          label="严重度调整"
                        />
                        <InlineEditable
                          storageKey="simulation::alerts::row"
                          rowId={event.id}
                          fieldKey="ack_note"
                          type="text"
                          placeholder="处理备注"
                          label="确认处理备注"
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description={
                    events.length > 0 && prefs.severityFilter !== 'all'
                      ? `当前「${LEVEL_LABELS[prefs.severityFilter]}」筛选下无匹配事件（共 ${events.length} 条运行事件）`
                      : status === 'completed'
                        ? '本次运行已完成且未产生事件记录；可点击右上角「开始」重新运行'
                        : '暂无运行事件，启动仿真后将实时显示'
                  }
                >
                  {events.length > 0 && prefs.severityFilter !== 'all' && (
                    <Button size="small" onClick={() => updatePrefs({ severityFilter: 'all' })}>
                      查看全部 {events.length} 条事件
                    </Button>
                  )}
                </Empty>
              ),
            },
          ]}
        />
      </Card>
    </div>
  );
}
