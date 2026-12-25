import { useState, useRef, useEffect, useLayoutEffect } from 'react';
import { App, Avatar, Badge, Button, Drawer, Dropdown, Form, Input, Layout, List, Menu, Modal, Select, type MenuProps } from 'antd';
import {
  AppstoreOutlined,
  BarChartOutlined,
  BellOutlined,
  CaretDownOutlined,
  CheckOutlined,
  LineChartOutlined,
  LogoutOutlined,
  PlusOutlined,
  ReadOutlined,
  RobotOutlined,
  SearchOutlined,
  SettingOutlined,
  ThunderboltOutlined,
  UserOutlined,
  WarningFilled,
  CheckCircleFilled,
  FileTextFilled,
  FolderOutlined,
  InfoCircleFilled,
  MenuOutlined,
  AuditOutlined,
  NodeIndexOutlined,
} from '@ant-design/icons';
import gsap from 'gsap';
import { useLocation, useNavigate } from 'react-router-dom';
import { SIDE_MENUS, TOP_MENUS } from '@/constants/menu';
import { useAppStore } from '@/stores/useAppStore';
import { filterNotifications, useNotificationStore } from '@/stores/useNotificationStore';
import { useMarkAllNotificationsRead, useMarkNotificationRead, useNotificationStream, useNotifications } from '@/api/modules/notificationApi';
import { createProject, mockLogout, usePlatformSearch, useProjects } from '@/api/modules';
import { getApiErrorMessage } from '@/api/errorMessage';
import { queryClient } from '@/api/queryClient';
import { useProjectStore } from '@/stores/useProjectStore';
import './MainLayout.css';

const { Header, Content } = Layout;

const iconMap: Record<string, React.ReactNode> = {
  home: <AppstoreOutlined />,
  projects: <FolderOutlined />,
  simulation: <ThunderboltOutlined />,
  evolution: <LineChartOutlined />,
  report: <BarChartOutlined />,
  resource: <ReadOutlined />,
  orchestration: <NodeIndexOutlined />,
  help: <RobotOutlined />,
};

const searchTypeIconMap: Record<string, React.ReactNode> = {
  project: <FolderOutlined />,
  scene: <AppstoreOutlined />,
  report: <BarChartOutlined />,
  template: <ReadOutlined />,
};

const notifIconMap: Record<string, React.ReactNode> = {
  alert: <WarningFilled style={{ color: '#be6156' }} />,
  task: <CheckCircleFilled style={{ color: '#4e8c6e' }} />,
  report: <FileTextFilled style={{ color: '#b5835f' }} />,
  system: <InfoCircleFilled style={{ color: '#6b8896' }} />,
};

interface MainLayoutProps {
  children: React.ReactNode;
  variant?: 'default' | 'wide';
}

export function MainLayout({ children, variant = 'default' }: MainLayoutProps) {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const location = useLocation();
  const user = useAppStore((s) => s.user);
  const logoutStore = useAppStore((s) => s.logout);
  const clearActiveProject = useProjectStore((s) => s.clearActiveProject);
  const [searchFocused, setSearchFocused] = useState(false);
  const [searchText, setSearchText] = useState('');
  const [notifOpen, setNotifOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [createProjectOpen, setCreateProjectOpen] = useState(false);
  const [creatingProject, setCreatingProject] = useState(false);
  const [createProjectForm] = Form.useForm<{ name: string; requirement?: string }>();
  const [avatarFailed, setAvatarFailed] = useState(false);
  const searchRef = useRef<HTMLDivElement>(null);
  const routeStageRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setAvatarFailed(false);
  }, [user?.avatar]);

  // ===== 全局项目上下文 =====
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  const activeProject = useProjectStore((s) => s.activeProject);
  const setActiveProject = useProjectStore((s) => s.setActiveProject);
  const { data: allProjects = [] } = useProjects();
  const selectableProjects = allProjects.filter((project) => project.status !== 'archived');
  const visibleProjects = [...selectableProjects]
    .sort((left, right) => Number(right.id === activeProjectId) - Number(left.id === activeProjectId) || left.name.localeCompare(right.name, 'zh-CN'))
    .slice(0, 12);
  const projectMenuItems: MenuProps['items'] = [
    ...visibleProjects.map((p) => ({
      key: p.id,
      label: (
        <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          {p.id === activeProjectId && <CheckOutlined style={{ color: '#4e8c6e' }} />}
          <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.name}</span>
        </span>
      ),
      onClick: () => {
        setActiveProject(p);
        message.success(`已切换至「${p.name}」`);
      },
    })),
    ...(selectableProjects.length > visibleProjects.length ? [{
      key: 'more-projects',
      label: `查看其余 ${selectableProjects.length - visibleProjects.length} 个项目`,
      onClick: () => navigate('/projects'),
    }] : []),
    { type: 'divider' },
    { key: 'manage-projects', label: '管理全部项目', icon: <FolderOutlined />, onClick: () => navigate('/projects') },
    { key: 'new-project', label: '新建项目', icon: <PlusOutlined />, onClick: () => setCreateProjectOpen(true) },
  ];

  const handleCreateProject = async () => {
    try {
      const values = await createProjectForm.validateFields();
      setCreatingProject(true);
      const created = await createProject({
        name: values.name.trim(),
        requirement: (values.requirement ?? '').trim(),
      });
      await queryClient.invalidateQueries({ queryKey: ['projects'] });
      setActiveProject(created);
      createProjectForm.resetFields();
      setCreateProjectOpen(false);
      message.success(`已创建并切换至「${created.name}」`);
    } catch (error) {
      if (error && typeof error === 'object' && 'errorFields' in error) return;
      message.error(getApiErrorMessage(error, '创建项目失败'));
    } finally {
      setCreatingProject(false);
    }
  };

  const notifItems = useNotificationStore((s) => s.items);
  const setNotifItems = useNotificationStore((s) => s.setItems);
  const markAllRead = useNotificationStore((s) => s.markAllRead);
  const markRead = useNotificationStore((s) => s.markRead);
  const markReadMutation = useMarkNotificationRead();
  const markAllReadMutation = useMarkAllNotificationsRead();

  // Establish real-time notification WebSocket connection
  useNotificationStream();

  // 顶部铃铛与通知页共用同一真实数据源：真实 API 查询 → store（唯一事实链）
  const { data: apiNotifications } = useNotifications();
  useEffect(() => {
    if (apiNotifications) setNotifItems(apiNotifications);
  }, [apiNotifications, setNotifItems]);

  const { data: searchSuggestions = [] } = usePlatformSearch(searchText);
  const suggestions = searchSuggestions.slice(0, 5);
  const visibleNotifications = filterNotifications(notifItems, user?.preferences);
  const unreadNotifications = visibleNotifications.filter((item) => !item.read);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setSearchFocused(false);
      }
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);
  useLayoutEffect(() => {
    const stage = routeStageRef.current;
    if (!stage || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    const context = gsap.context(() => {
      gsap.fromTo(
        stage,
        { autoAlpha: 0, y: 12 },
        { autoAlpha: 1, y: 0, duration: 0.42, ease: 'power3.out', clearProps: 'transform,opacity,visibility' },
      );

    }, stage);

    return () => context.revert();
  }, [location.pathname, location.search]);
  const activeKey = TOP_MENUS.find((m) =>
    m.key === 'home' ? location.pathname === '/' : location.pathname.startsWith(m.path),
  )?.key ?? '';

  const menuItems: MenuProps['items'] = TOP_MENUS.map((m) => ({
    key: m.key,
    label: m.label,
    icon: iconMap[m.key],
  }));
  const mobileSimulationItems: MenuProps['items'] = SIDE_MENUS.filter((item, index, items) =>
    items.findIndex((candidate) => candidate.path === item.path) === index,
  ).map((item) => ({ key: item.path, label: item.label }));

  const handleLogout = async () => {
    try {
      await mockLogout();
    } catch {
      // 即使后端 token 已失效或网络异常，也必须完成本地登出清理
    } finally {
      logoutStore();
      clearActiveProject();
      setNotifItems([]);
      queryClient.clear();
      message.success('已退出登录');
      navigate('/login', { replace: true });
    }
  };

  const handleMarkNotifRead = async (id: string, targetUrl?: string) => {
    try {
      await markReadMutation.mutateAsync(id);
      markRead(id);
      if (targetUrl) {
        setNotifOpen(false);
        navigate(targetUrl);
      }
    } catch (error) {
      message.error(getApiErrorMessage(error, '标记已读失败'));
    }
  };

  const handleMarkAllNotifRead = async () => {
    try {
      await markAllReadMutation.mutateAsync();
      markAllRead();
      message.success('已全部标为已读');
    } catch (error) {
      message.error(getApiErrorMessage(error, '操作失败，请稍后重试'));
    }
  };

  const userMenu: MenuProps['items'] = [
    { key: 'profile', label: '个人中心', icon: <UserOutlined />, onClick: () => navigate('/account/profile') },
    { key: 'settings', label: '账户设置', icon: <SettingOutlined />, onClick: () => navigate('/account/settings') },
    { key: 'preferences', label: '界面与通知偏好', icon: <SettingOutlined />, onClick: () => navigate('/account/preferences') },
    ...(user?.role === 'admin' ? [{ key: 'audit', label: '审计日志', icon: <AuditOutlined />, onClick: () => navigate('/audit-logs') }] : []),
    { type: 'divider' },
    { key: 'logout', label: '退出登录', icon: <LogoutOutlined />, onClick: handleLogout },
  ];

  const handleSearch = (value: string) => {
    if (value.trim()) {
      navigate(`/search?q=${encodeURIComponent(value.trim())}`);
      setSearchFocused(false);
    }
  };

  return (
    <Layout className="ican-main-layout">
      <Header className="ican-main-header">
        <div
          className="ican-logo"
          onClick={() => navigate('/')}
          role="button"
          tabIndex={0}
          aria-label="返回首页"
          onKeyDown={(event) => { if (event.key === 'Enter') navigate('/'); }}
        >
          <div className="ican-logo-icon">
            <svg viewBox="0 0 32 32" width="28" height="28">
              <defs>
                <linearGradient id="logoG" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0" stopColor="#dfbf9c" />
                  <stop offset="1" stopColor="#b5835f" />
                </linearGradient>
              </defs>
              <rect width="32" height="32" rx="6" fill="#44372d" />
              <path d="M8 22 L16 8 L24 22 Z" fill="url(#logoG)" />
              <circle cx="16" cy="20" r="2.5" fill="#44372d" />
            </svg>
          </div>
          <div className="ican-logo-text">
            <div className="title">一言造厂</div>
            <div className="subtitle">AI 无人仓生成与进化平台</div>
          </div>
        </div>

        <Menu
          theme="dark"
          mode="horizontal"
          disabledOverflow
          selectedKeys={activeKey ? [activeKey] : []}
          items={menuItems}
          onClick={({ key }) => {
            const target = TOP_MENUS.find((m) => m.key === key);
            if (target) navigate(target.path);
          }}
          className="ican-top-menu"
        />

        <div className="ican-header-right" ref={searchRef}>
          <div className="search-wrapper">
            <Input
              placeholder="搜索项目、场景、报告..."
              prefix={<SearchOutlined style={{ color: '#d4c3b0' }} />}
              className="ican-search-input"
              allowClear
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              onFocus={() => setSearchFocused(true)}
              onPressEnter={() => handleSearch(searchText)}
            />
            {searchFocused && suggestions.length > 0 && (
              <div className="search-suggestions">
                {suggestions.map((s) => (
                  <div
                    key={s.id}
                    className="suggestion-row"
                    role="button"
                    tabIndex={0}
                    onClick={() => { navigate(s.url); setSearchFocused(false); setSearchText(''); }}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault();
                        navigate(s.url);
                        setSearchFocused(false);
                        setSearchText('');
                      }
                    }}
                  >
                    <span className="suggestion-icon">{searchTypeIconMap[s.type] ?? <SearchOutlined />}</span>
                    <div className="suggestion-body">
                      <div className="suggestion-title">{s.title}</div>
                      <div className="suggestion-desc">{s.description}</div>
                    </div>
                  </div>
                ))}
                <div className="suggestion-all" onClick={() => handleSearch(searchText)}>
                  查看全部结果 &rarr;
                </div>
              </div>
            )}
          </div>
          <Badge count={unreadNotifications.length} size="small" offset={[-2, 4]}>
            <Button
              type="text"
              icon={<BellOutlined style={{ color: '#fff', fontSize: 18 }} />}
              onClick={() => setNotifOpen(true)}
            />
          </Badge>
          {/* 全局项目切换器 */}
          <Dropdown
            menu={{ items: projectMenuItems }}
            overlayClassName="ican-project-dropdown"
            placement="bottomRight"
            trigger={['click']}
          >
            <div className="ican-project-switcher" title={activeProject?.name ?? '选择项目'}>
              <FolderOutlined style={{ color: '#d8ba9a' }} />
              <span className="project-switcher-name">{activeProject?.name ?? '选择项目'}</span>
              <CaretDownOutlined style={{ color: '#d8c8b6', fontSize: 10 }} />
            </div>
          </Dropdown>
          <Dropdown menu={{ items: userMenu }} placement="bottomRight">
            <div className="ican-user">
              {user?.avatar && !avatarFailed ? (
                <img
                  src={user.avatar}
                  alt={user.name ?? ''}
                  className="avatar"
                  onError={() => setAvatarFailed(true)}
                />
              ) : (
                <Avatar size={28} icon={<UserOutlined />} style={{ backgroundColor: '#b5835f' }}>
                  {user?.name?.slice(0, 1).toUpperCase()}
                </Avatar>
              )}
              <span className="user-name">{user?.name ?? '未登录'}</span>
              <CaretDownOutlined style={{ color: '#d8c8b6', fontSize: 12 }} />
            </div>
          </Dropdown>
          <Button
            type="text"
            className="ican-mobile-menu-button"
            icon={<MenuOutlined />}
            aria-label="打开导航菜单"
            onClick={() => setMobileNavOpen(true)}
          />
        </div>
      </Header>

      <Content className={variant === 'wide' ? 'ican-content-wide' : 'ican-content'}>
        <div className="ican-route-stage" ref={routeStageRef} key={`${location.pathname}${location.search}`}>
          {children}
        </div>
      </Content>

      <Drawer
        title="功能导航"
        placement="left"
        open={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
        width="min(340px, 100vw)"
        className="ican-mobile-nav"
      >
        <div className="ican-mobile-nav-tools">
          <Input.Search
            aria-label="全局搜索"
            placeholder="搜索项目、场景、报告或模板"
            allowClear
            onSearch={(value) => { handleSearch(value); setMobileNavOpen(false); }}
          />
          <label className="ican-mobile-project-label" htmlFor="mobile-project-select">当前项目</label>
          <Select
            id="mobile-project-select"
            value={activeProjectId ?? undefined}
            placeholder="选择项目"
            showSearch
            optionFilterProp="label"
            options={allProjects.filter((project) => project.status !== 'archived').map((project) => ({ value: project.id, label: project.name }))}
            onChange={(projectId) => {
              const project = allProjects.find((item) => item.id === projectId);
              if (project) setActiveProject(project);
            }}
          />
        </div>
        <Menu
          mode="inline"
          selectedKeys={activeKey ? [activeKey] : []}
          items={menuItems}
          onClick={({ key }) => {
            const target = TOP_MENUS.find((item) => item.key === key);
            if (target) navigate(target.path);
            setMobileNavOpen(false);
          }}
        />
        {location.pathname.startsWith('/simulation') && (
          <div className="ican-mobile-simulation-nav">
            <div className="ican-mobile-nav-heading">仿真工作区</div>
            <Menu
              mode="inline"
              selectedKeys={[location.pathname]}
              items={mobileSimulationItems}
              onClick={({ key }) => {
                navigate(`${key}${location.search}`);
                setMobileNavOpen(false);
              }}
            />
          </div>
        )}
        <Button block icon={<FolderOutlined />} onClick={() => { navigate('/projects'); setMobileNavOpen(false); }}>
          管理全部项目
        </Button>
      </Drawer>

      <Drawer
        title={
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>消息通知 {unreadNotifications.length > 0 && <Badge count={unreadNotifications.length} style={{ marginLeft: 8 }} />}</span>
            <Button size="small" icon={<CheckOutlined />} loading={markAllReadMutation.isPending} onClick={() => void handleMarkAllNotifRead()}>
              全部标为已读
            </Button>
          </div>
        }
        open={notifOpen}
        onClose={() => setNotifOpen(false)}
        width="min(380px, 100vw)"
        extra={<Button type="link" onClick={() => { setNotifOpen(false); navigate('/notifications'); }}>查看全部</Button>}
      >
        <List
          dataSource={unreadNotifications.slice(0, 10)}
          locale={{ emptyText: '暂无未读通知' }}
          renderItem={(item) => (
            <div
              className="drawer-notif-row"
              onClick={() => void handleMarkNotifRead(item.id, item.targetUrl)}
            >
              <div className="drawer-notif-icon">{notifIconMap[item.type] ?? notifIconMap.system}</div>
              <div className="drawer-notif-body">
                <div className="drawer-notif-title">{item.title}</div>
                <div className="drawer-notif-time">{item.createdAt}</div>
              </div>
            </div>
          )}
        />
      </Drawer>
      <Modal
        title="新建项目"
        open={createProjectOpen}
        confirmLoading={creatingProject}
        okText="创建项目"
        cancelText="取消"
        onOk={() => void handleCreateProject()}
        onCancel={() => { setCreateProjectOpen(false); createProjectForm.resetFields(); }}
        destroyOnClose
      >
        <Form form={createProjectForm} layout="vertical" style={{ marginTop: 12 }}>
          <Form.Item
            name="name"
            label="项目名称"
            rules={[
              { required: true, message: '请输入项目名称' },
              { max: 120, message: '项目名称不超过 120 个字符' },
            ]}
          >
            <Input placeholder="例如：冷链华东高速无人仓" autoFocus />
          </Form.Item>
          <Form.Item name="requirement" label="初始需求说明（可选）">
            <Input.TextArea rows={3} placeholder="可先简要描述仓库面积、日均单量、AGV 与机械臂目标" />
          </Form.Item>
        </Form>
      </Modal>
    </Layout>
  );
}
