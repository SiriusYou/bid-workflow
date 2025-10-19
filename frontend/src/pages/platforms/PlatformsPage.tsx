/**
 * Platforms Page
 *
 * Platform monitoring and health status.
 */

import { Typography, Table, Badge, Button, Space } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';

const { Title } = Typography;

export default function PlatformsPage() {
  const columns = [
    { title: '平台名称', dataIndex: 'name', key: 'name' },
    { title: '平台代码', dataIndex: 'code', key: 'code' },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => {
        const statusMap: Record<string, { status: 'success' | 'error' | 'default'; text: string }> = {
          online: { status: 'success', text: '正常' },
          offline: { status: 'error', text: '离线' },
          maintenance: { status: 'default', text: '维护中' },
        };
        const config = statusMap[status] || statusMap.offline;
        return <Badge status={config.status} text={config.text} />;
      },
    },
    { title: '成功率', dataIndex: 'success_rate', key: 'success_rate', render: (rate: number) => `${rate}%` },
    { title: '响应时间', dataIndex: 'response_time', key: 'response_time', render: (time: number) => `${time}ms` },
    { title: '最后检查', dataIndex: 'last_check', key: 'last_check' },
    {
      title: '操作',
      key: 'action',
      render: () => (
        <Space size="middle">
          <a>查看详情</a>
          <a>强制刷新</a>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Title level={2}>平台监控</Title>
        <Button icon={<ReloadOutlined />}>刷新状态</Button>
      </div>

      <Table columns={columns} dataSource={[]} loading={false} pagination={false} />
    </div>
  );
}
