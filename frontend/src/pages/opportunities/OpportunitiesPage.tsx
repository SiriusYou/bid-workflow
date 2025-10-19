/**
 * Opportunities Page
 *
 * Opportunity discovery and management.
 */

import { Typography, Table, Button, Space } from 'antd';
import { PlusOutlined } from '@ant-design/icons';

const { Title } = Typography;

export default function OpportunitiesPage() {
  const columns = [
    { title: '标题', dataIndex: 'title', key: 'title' },
    { title: '来源平台', dataIndex: 'platform', key: 'platform' },
    { title: '发布时间', dataIndex: 'created_at', key: 'created_at' },
    { title: '截止时间', dataIndex: 'deadline', key: 'deadline' },
    {
      title: '操作',
      key: 'action',
      render: () => (
        <Space size="middle">
          <a>查看</a>
          <a>转换为标书</a>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Title level={2}>机会发现</Title>
        <Button type="primary" icon={<PlusOutlined />}>
          手动添加
        </Button>
      </div>

      <Table columns={columns} dataSource={[]} loading={false} pagination={{ pageSize: 10 }} />
    </div>
  );
}
