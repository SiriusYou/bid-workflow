/**
 * SubscriptionList Component
 *
 * User Story 4: Manage Subscription Lifecycle (Priority: P2)
 *
 * Features (T075-T077):
 * - T075: Pause/resume toggle for each subscription (update is_active via API)
 * - T077: Delete confirmation modal with audit trail preservation notice
 * - Display subscription details with match statistics
 * - Edit button integration (handled by parent SubscriptionsPage)
 *
 * Columns:
 * - Name
 * - Keywords
 * - Regions
 * - Match count (7-day)
 * - Status (active/paused toggle)
 * - Actions (edit, delete)
 */

import React, { useState, useEffect } from 'react';
import { Table, Switch, Button, Tag, Space, Modal, message } from 'antd';
import { EditOutlined, DeleteOutlined, ExclamationCircleOutlined } from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import dayjs from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import 'dayjs/locale/zh-cn';
import {
  SubscriptionSummary,
  SubscriptionAnalytics,
  subscriptionService,
} from '../services/subscriptionService';

dayjs.extend(relativeTime);
dayjs.locale('zh-cn');

interface SubscriptionListProps {
  subscriptions: SubscriptionSummary[];
  loading: boolean;
  onRefresh: () => void;
  onEdit: (subscription: SubscriptionSummary) => void;
}

const SubscriptionList: React.FC<SubscriptionListProps> = ({
  subscriptions,
  loading,
  onRefresh,
  onEdit,
}) => {
  const [toggleLoading, setToggleLoading] = useState<Record<string, boolean>>({});
  const [analyticsData, setAnalyticsData] = useState<Record<string, SubscriptionAnalytics>>({});

  /**
   * T052a: Fetch analytics data for all subscriptions on mount/refresh
   * Loads match_rate statistics for FR-033 display
   */
  useEffect(() => {
    const fetchAnalytics = async () => {
      if (subscriptions.length === 0) return;

      const analyticsMap: Record<string, SubscriptionAnalytics> = {};

      // Fetch analytics for each subscription in parallel
      await Promise.allSettled(
        subscriptions.map(async (sub) => {
          try {
            const analytics = await subscriptionService.getSubscriptionAnalytics(sub.id);
            analyticsMap[sub.id] = analytics;
          } catch (error) {
            console.error(`Failed to fetch analytics for subscription ${sub.id}:`, error);
            // Silent fail - UI will show fallback
          }
        })
      );

      setAnalyticsData(analyticsMap);
    };

    fetchAnalytics();
  }, [subscriptions]);

  /**
   * T075: Handle subscription pause/resume toggle
   * Calls API to update is_active status
   */
  const handleToggleStatus = async (id: string, currentStatus: boolean) => {
    setToggleLoading((prev) => ({ ...prev, [id]: true }));

    try {
      const newStatus = !currentStatus;
      await subscriptionService.toggleSubscriptionStatus(id, newStatus);

      message.success(newStatus ? '订阅已激活' : '订阅已暂停');
      onRefresh(); // Refresh list to show updated status
    } catch (error: any) {
      console.error('Toggle status failed:', error);

      // Handle specific error cases
      if (error.response?.status === 403) {
        message.error('权限不足,无法修改此订阅');
      } else if (error.response?.status === 404) {
        message.error('订阅不存在');
      } else {
        message.error('状态更新失败,请重试');
      }
    } finally {
      setToggleLoading((prev) => ({ ...prev, [id]: false }));
    }
  };

  /**
   * T077: Show delete confirmation modal
   * Displays warning about historical match preservation
   */
  const showDeleteConfirm = (subscription: SubscriptionSummary) => {
    Modal.confirm({
      title: '确认删除订阅',
      icon: <ExclamationCircleOutlined />,
      content: (
        <div>
          <p>
            确定要删除订阅 <strong>"{subscription.name}"</strong> 吗?
          </p>
          <p style={{ color: '#666', fontSize: '12px', marginTop: '12px' }}>
            ℹ️ 注意: 删除后订阅将无法恢复,但历史匹配记录会保留以满足审计要求 (FR-027)。
          </p>
        </div>
      ),
      okText: '确认删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await subscriptionService.deleteSubscription(subscription.id);
          message.success('订阅已删除');
          onRefresh();
        } catch (error: any) {
          console.error('Delete failed:', error);

          if (error.response?.status === 403) {
            message.error('权限不足,无法删除此订阅');
          } else if (error.response?.status === 404) {
            message.error('订阅不存在');
          } else {
            message.error('删除失败,请重试');
          }
        }
      },
    });
  };

  const columns: ColumnsType<SubscriptionSummary> = [
    {
      title: '订阅名称',
      dataIndex: 'name',
      key: 'name',
      width: 200,
      render: (name: string, record: SubscriptionSummary) => (
        <div>
          <div style={{ fontWeight: 500 }}>{name}</div>
          <div style={{ fontSize: '12px', color: '#999' }}>
            创建于 {dayjs(record.created_at).format('YYYY-MM-DD')}
          </div>
        </div>
      ),
    },
    {
      title: '关键词',
      dataIndex: 'keywords',
      key: 'keywords',
      width: 250,
      render: (keywords: string[]) => (
        <Space size={[0, 4]} wrap>
          {keywords.map((keyword, index) => (
            <Tag key={index} color="blue">
              {keyword}
            </Tag>
          ))}
        </Space>
      ),
    },
    {
      title: '地区',
      dataIndex: 'regions',
      key: 'regions',
      width: 200,
      render: (regions?: string[]) =>
        regions && regions.length > 0 ? (
          <Space size={[0, 4]} wrap>
            {regions.map((region, index) => (
              <Tag key={index} color="green">
                {region}
              </Tag>
            ))}
          </Space>
        ) : (
          <span style={{ color: '#999' }}>不限</span>
        ),
    },
    {
      title: '匹配率 (7天)',
      dataIndex: 'match_count_7d',
      key: 'match_rate',
      width: 150,
      align: 'center',
      render: (count: number, record: SubscriptionSummary) => {
        const analytics = analyticsData[record.id];
        const matchRate = analytics?.match_rate;
        const opportunitiesCount = analytics?.opportunities_count ?? 0;

        // Determine display color based on match rate and threshold (FR-033 specification)
        const getColor = () => {
          if (matchRate === undefined || opportunitiesCount < 10) return '#999'; // Gray for insufficient data
          if (matchRate < 40) return '#ff4d4f'; // Red: <40% (FR-033)
          if (matchRate < 70) return '#faad14'; // Yellow: 40-69% (FR-033)
          return '#52c41a'; // Green: ≥70% (FR-033)
        };

        return (
          <div>
            {/* T052a: FR-033 match rate percentage display */}
            <div style={{ fontSize: '20px', fontWeight: 600, color: getColor() }}>
              {matchRate !== undefined ? `${matchRate.toFixed(1)}%` : `${count}`}
            </div>
            {record.last_match_at && (
              <div style={{ fontSize: '11px', color: '#999' }}>
                最近: {dayjs(record.last_match_at).fromNow()}
              </div>
            )}
            {/* T052a: FR-033 threshold message */}
            <div style={{ fontSize: '10px', color: '#aaa', marginTop: '4px' }}>
              {opportunitiesCount >= 10
                ? '7天滚动窗口'
                : opportunitiesCount > 0
                  ? `需≥10个机会 (当前${opportunitiesCount})`
                  : '需≥10个机会'
              }
            </div>
            {/* FR-033 threshold warning badge - Option A: UI warning only (workshop decision 2025-10-31) */}
            {matchRate !== undefined && matchRate < 10 && opportunitiesCount >= 10 && (
              <div style={{ fontSize: '10px', color: '#ff4d4f', marginTop: '2px', fontWeight: 500 }}>
                ⚠️ 低匹配率
              </div>
            )}
          </div>
        );
      },
    },
    {
      title: '状态',
      dataIndex: 'is_active',
      key: 'is_active',
      width: 100,
      align: 'center',
      render: (is_active: boolean, record: SubscriptionSummary) => (
        <div style={{ textAlign: 'center' }}>
          <Switch
            checked={is_active}
            loading={toggleLoading[record.id]}
            onChange={() => handleToggleStatus(record.id, is_active)}
            checkedChildren="激活"
            unCheckedChildren="暂停"
          />
        </div>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      width: 150,
      align: 'center',
      render: (_: any, record: SubscriptionSummary) => (
        <Space>
          <Button
            type="link"
            icon={<EditOutlined />}
            onClick={() => onEdit(record)}
          >
            编辑
          </Button>
          <Button
            type="link"
            danger
            icon={<DeleteOutlined />}
            onClick={() => showDeleteConfirm(record)}
          >
            删除
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <Table
      columns={columns}
      dataSource={subscriptions}
      loading={loading}
      rowKey="id"
      pagination={{
        pageSize: 20,
        showSizeChanger: true,
        showTotal: (total) => `共 ${total} 条订阅`,
      }}
      locale={{
        emptyText: '暂无订阅,请创建新订阅',
      }}
    />
  );
};

export default SubscriptionList;
