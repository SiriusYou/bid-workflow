/**
 * Subscriptions Page
 *
 * Subscription management and matching configuration.
 */

import { Typography, Table, Tag, Button, Space } from 'antd';
import { PlusOutlined } from '@ant-design/icons';

const { Title } = Typography;

export default function SubscriptionsPage() {
  const columns = [
    { title: '订阅名称', dataIndex: 'name', key: 'name' },
    { title: '关键词', dataIndex: 'keywords', key: 'keywords' },
    { title: '地区', dataIndex: 'region', key: 'region' },
    {
      title: '状态',
      dataIndex: 'is_active',
      key: 'is_active',
      render: (active: boolean) => (
        <Tag color={active ? 'green' : 'default'}>{active ? '启用' : '禁用'}</Tag>
      ),
    },
    {
      title: '操作',
      key: 'action',
      render: () => (
        <Space size="middle">
          <a>编辑</a>
          <a>删除</a>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Title level={2}>订阅管理</Title>
        <Button type="primary" icon={<PlusOutlined />}>
          新建订阅
        </Button>
      </div>

      <Table columns={columns} dataSource={[]} loading={false} pagination={{ pageSize: 10 }} />
    </div>
  );
}
