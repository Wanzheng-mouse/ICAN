import { useMemo, useState } from 'react';
import {
  App, Button, Card, Descriptions, Drawer, Form, Input, InputNumber, Modal, Popconfirm,
  Select, Space, Table, Tabs, Tag, Timeline,
} from 'antd';
import {
  DeleteOutlined, PlusOutlined, SearchOutlined,
  StopOutlined, EyeOutlined,
} from '@ant-design/icons';
import { useProjectStore } from '@/stores/useProjectStore';
import {
  useCancelOrder, useCreateOrder, useDeleteOrder, useProjectOrder,
  useProjectOrders, useUpdateOrder, type OrderDTO,
} from '@/api/modules/businessApi';

const STATUS_COLORS: Record<string, string> = {
  CREATED: 'default', ALLOCATED: 'blue', PICKING: 'processing', TRANSPORTING: 'cyan',
  WAITING_UNLOAD: 'geekblue', UNLOADING: 'purple', PACKING: 'magenta', READY_TO_SHIP: 'gold',
  SHIPPED: 'green', COMPLETED: 'success', BLOCKED: 'orange', FAILED: 'error', CANCELLED: 'default',
};

export default function OrdersPage() {
  const { message: msg } = App.useApp();
  const activeProjectId = useProjectStore((s) => s.activeProjectId);
  const activeProject = useProjectStore((s) => s.activeProject);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [statusFilter, setStatusFilter] = useState<string | undefined>();
  const [typeFilter, setTypeFilter] = useState<string | undefined>();
  const [search, setSearch] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);
  const [createForm] = Form.useForm();

  const ordersQuery = useProjectOrders(activeProjectId, { page, pageSize, status: statusFilter, type: typeFilter, search: search || undefined });
  const detailQuery = useProjectOrder(activeProjectId, detailId);
  const createMutation = useCreateOrder(activeProjectId);
  const updateMutation = useUpdateOrder(activeProjectId);
  const cancelMutation = useCancelOrder(activeProjectId);
  const deleteMutation = useDeleteOrder(activeProjectId);

  const orders = ordersQuery.data?.items ?? [];
  const total = ordersQuery.data?.total ?? 0;

  const columns = useMemo(() => [
    {
      title: '订单编号', dataIndex: 'order_no', key: 'order_no',
      render: (v: string, row: OrderDTO) => (
        <a onClick={() => setDetailId(row.id)}><b>{v}</b></a>
      ),
    },
    {
      title: '类型', dataIndex: 'type', key: 'type',
      render: (v: string) => <Tag color={v === 'inbound' ? 'green' : 'blue'}>{v === 'inbound' ? '入库' : '出库'}</Tag>,
    },
    { title: 'SKU', dataIndex: 'sku', key: 'sku' },
    { title: '数量', dataIndex: 'quantity', key: 'quantity' },
    { title: '包装', dataIndex: 'package_type', key: 'package_type' },
    { title: '重量', dataIndex: 'weight', key: 'weight', render: (v: number) => `${v} kg` },
    {
      title: '优先级', dataIndex: 'priority', key: 'priority',
      render: (v: number) => <Tag color={v >= 5 ? 'red' : v >= 3 ? 'orange' : 'default'}>P{v}</Tag>,
    },
    {
      title: '状态', dataIndex: 'status', key: 'status',
      render: (v: string) => <Tag color={STATUS_COLORS[v] ?? 'default'}>{v}</Tag>,
    },
    {
      title: '操作', key: 'action', fixed: 'right' as const,
      render: (_: unknown, row: OrderDTO) => (
        <Space size={4}>
          <Button size="small" icon={<EyeOutlined />} onClick={() => setDetailId(row.id)}>详情</Button>
          {row.status === 'CREATED' && (
            <>
              <Popconfirm
                title="确认取消该订单？"
                onConfirm={() => void cancelMutation.mutateAsync(row.id).then(() => msg.success('订单已取消')).catch((e) => msg.error(e.message))}
              >
                <Button size="small" danger icon={<StopOutlined />}>取消</Button>
              </Popconfirm>
              <Popconfirm
                title="确认删除该订单？"
                onConfirm={() => void deleteMutation.mutateAsync(row.id).then(() => msg.success('订单已删除')).catch((e) => msg.error(e.message))}
              >
                <Button size="small" danger icon={<DeleteOutlined />}>删除</Button>
              </Popconfirm>
            </>
          )}
          {(row.status === 'BLOCKED' || row.status === 'FAILED') && (
            <Button
              size="small"
              onClick={() => void updateMutation.mutateAsync({ orderId: row.id, changes: { status: 'CREATED' } }).then(() => msg.success('已重置')).catch((e) => msg.error(e.message))}
            >
              重置
            </Button>
          )}
        </Space>
      ),
    },
  ], [cancelMutation, deleteMutation, msg, updateMutation]);

  const handleCreate = async () => {
    try {
      const values = await createForm.validateFields();
      const type = values.type ?? 'outbound';
      await createMutation.mutateAsync({
        type,
        priority: values.priority ?? 3,
        items: [{
          sku: values.sku || `SKU-${Date.now() % 10000}`,
          quantity: values.quantity ?? 1,
          weight: values.weight ?? 2.5,
          package_type: values.package_type ?? 'tote',
        }],
        source_location: type === 'inbound' ? 'receiving' : 'storage',
        destination: type === 'inbound' ? 'storage' : 'outbound',
      });
      msg.success('订单创建成功，任务将由任务规划器自动生成');
      setCreateOpen(false);
      createForm.resetFields();
    } catch (e) {
      if (e instanceof Error) msg.error(e.message);
    }
  };

  if (!activeProjectId) {
    return (
      <div className="page-container">
        <Card><div style={{ padding: 48, textAlign: 'center', color: '#94a3b8' }}>请先选择项目</div></Card>
      </div>
    );
  }

  return (
    <div className="page-container">
      <div className="page-header">
        <div className="page-header-left">
          <h1 className="page-header-title">订单管理</h1>
          <p className="page-header-description">项目「{activeProject?.name}」的入库/出库订单，创建后由任务规划器自动拆解任务链。</p>
        </div>
        <div className="page-header-actions">
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>新增订单</Button>
        </div>
      </div>

      <div className="filter-bar" style={{ marginBottom: 16 }}>
        <Input
          prefix={<SearchOutlined />}
          placeholder="搜索订单号 / SKU"
          style={{ width: 240 }}
          allowClear
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1); }}
        />
        <Select
          placeholder="状态"
          style={{ width: 140 }}
          allowClear
          value={statusFilter}
          onChange={(v) => { setStatusFilter(v); setPage(1); }}
          options={Object.keys(STATUS_COLORS).map((s) => ({ value: s, label: s }))}
        />
        <Select
          placeholder="类型"
          style={{ width: 120 }}
          allowClear
          value={typeFilter}
          onChange={(v) => { setTypeFilter(v); setPage(1); }}
          options={[{ value: 'inbound', label: '入库' }, { value: 'outbound', label: '出库' }]}
        />
      </div>

      <Card
        className="app-card"
        title="订单列表"
        extra={<Tag color="blue">共 {total} 单</Tag>}
      >
        <Table
          rowKey="id"
          size="middle"
          loading={ordersQuery.isLoading}
          dataSource={orders}
          columns={columns}
          pagination={{
            current: page, pageSize, total,
            onChange: (p, ps) => { setPage(p); setPageSize(ps); },
            showSizeChanger: true, showTotal: (t) => `共 ${t} 条`,
          }}
        />
      </Card>

      {/* 创建订单 */}
      <Modal
        title="新增订单"
        open={createOpen}
        onOk={() => void handleCreate()}
        onCancel={() => setCreateOpen(false)}
        confirmLoading={createMutation.isPending}
        okText="创建"
      >
        <Form form={createForm} layout="vertical" initialValues={{ type: 'outbound', priority: 3, quantity: 1, weight: 2.5, package_type: 'tote' }}>
          <Form.Item name="type" label="订单类型">
            <Select options={[{ value: 'inbound', label: '入库' }, { value: 'outbound', label: '出库' }]} />
          </Form.Item>
          <Form.Item name="sku" label="SKU">
            <Input placeholder="SKU-1001（留空自动生成）" />
          </Form.Item>
          <Space size={16} style={{ display: 'flex' }}>
            <Form.Item name="quantity" label="数量">
              <InputNumber min={1} max={100000} style={{ width: 120 }} />
            </Form.Item>
            <Form.Item name="weight" label="重量(kg)">
              <InputNumber min={0} step={0.1} style={{ width: 120 }} />
            </Form.Item>
            <Form.Item name="package_type" label="包装">
              <Select style={{ width: 120 }} options={[{ value: 'tote', label: '料箱' }, { value: 'carton', label: '纸箱' }, { value: 'pallet', label: '托盘' }]} />
            </Form.Item>
          </Space>
          <Form.Item name="priority" label="优先级">
            <Select options={[1, 2, 3, 4, 5].map((p) => ({ value: p, label: `P${p}` }))} />
          </Form.Item>
        </Form>
      </Modal>

      {/* 详情 Drawer */}
      <Drawer
        title={detailQuery.data ? `订单 ${detailQuery.data.order_no}` : '订单详情'}
        open={Boolean(detailId)}
        onClose={() => setDetailId(null)}
        width={560}
      >
        {detailQuery.isLoading ? <div style={{ padding: 40, textAlign: 'center' }}>加载中…</div> : detailQuery.data ? (
          <Tabs
            items={[
              {
                key: 'basic', label: '基本信息',
                children: (
                  <Descriptions column={1} size="small" bordered>
                    <Descriptions.Item label="订单编号">{detailQuery.data.order_no}</Descriptions.Item>
                    <Descriptions.Item label="类型">{detailQuery.data.type === 'inbound' ? '入库' : '出库'}</Descriptions.Item>
                    <Descriptions.Item label="状态"><Tag color={STATUS_COLORS[detailQuery.data.status]}>{detailQuery.data.status}</Tag></Descriptions.Item>
                    <Descriptions.Item label="优先级">P{detailQuery.data.priority}</Descriptions.Item>
                    <Descriptions.Item label="当前环节">{detailQuery.data.current_stage}</Descriptions.Item>
                    <Descriptions.Item label="SKU">{detailQuery.data.sku} × {detailQuery.data.quantity}</Descriptions.Item>
                    <Descriptions.Item label="包装 / 重量">{detailQuery.data.package_type} / {detailQuery.data.weight} kg</Descriptions.Item>
                    <Descriptions.Item label="源位置">{detailQuery.data.source_location}</Descriptions.Item>
                    <Descriptions.Item label="目的地">{detailQuery.data.destination}</Descriptions.Item>
                    <Descriptions.Item label="创建时间">{detailQuery.data.created_at ? new Date(detailQuery.data.created_at).toLocaleString() : '—'}</Descriptions.Item>
                  </Descriptions>
                ),
              },
              {
                key: 'items', label: '货物',
                children: (
                  <Table
                    rowKey="id"
                    size="small"
                    pagination={false}
                    dataSource={detailQuery.data.items}
                    columns={[
                      { title: 'SKU', dataIndex: 'sku' },
                      { title: '数量', dataIndex: 'quantity' },
                      { title: '重量', dataIndex: 'weight', render: (v: number) => `${v} kg` },
                      { title: '包装', dataIndex: 'package_type' },
                    ]}
                  />
                ),
              },
              {
                key: 'tasks', label: '任务链',
                children: (
                  <Timeline
                    items={[
                      { color: 'blue', children: 'OUTBOUND_PICKUP — 取货任务' },
                      { color: 'cyan', children: 'TRANSPORT — 运输到下料站' },
                      { color: 'purple', children: 'ROBOT_UNLOAD — 机械臂下料' },
                      { color: 'magenta', children: 'PACKING — 包装' },
                      { color: 'green', children: 'SHIP — 出库' },
                    ]}
                  />
                ),
              },
            ]}
          />
        ) : <div style={{ padding: 40, textAlign: 'center', color: '#94a3b8' }}>订单不存在</div>}
      </Drawer>
    </div>
  );
}
