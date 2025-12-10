/**
 * Main Layout Component
 *
 * Provides the main application layout with:
 * - Header with logo and user menu
 * - Collapsible sidebar navigation
 * - Content area with breadcrumbs
 * - Footer with system information
 *
 * Features:
 * - Responsive design (mobile-friendly)
 * - Collapsible sidebar
 * - Breadcrumb navigation
 * - User profile menu
 * - Active route highlighting
 */

import { useState } from 'react';
import { Layout, Menu, Breadcrumb, Dropdown, Avatar, Space, Typography, Button } from 'antd';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import {
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  DashboardOutlined,
  SearchOutlined,
  BellOutlined,
  AppstoreOutlined,
  UserOutlined,
  LogoutOutlined,
  SettingOutlined,
} from '@ant-design/icons';
import type { MenuProps } from 'antd';

const { Header, Sider, Content, Footer } = Layout;
const { Text } = Typography;

interface MenuItem {
  key: string;
  icon: React.ReactNode;
  label: string;
  path: string;
}

/**
 * Main navigation menu items
 */
const menuItems: MenuItem[] = [
  {
    key: 'dashboard',
    icon: <DashboardOutlined />,
    label: '工作台',
    path: '/dashboard',
  },
  {
    key: 'opportunities',
    icon: <SearchOutlined />,
    label: '机会发现',
    path: '/opportunities',
  },
  {
    key: 'subscriptions',
    icon: <BellOutlined />,
    label: '订阅管理',
    path: '/subscriptions',
  },
  {
    key: 'platforms',
    icon: <AppstoreOutlined />,
    label: '平台监控',
    path: '/platforms',
  },
];

/**
 * User profile dropdown menu
 */
const userMenuItems: MenuProps['items'] = [
  {
    key: 'profile',
    icon: <UserOutlined />,
    label: '个人资料',
  },
  {
    key: 'settings',
    icon: <SettingOutlined />,
    label: '系统设置',
  },
  {
    type: 'divider',
  },
  {
    key: 'logout',
    icon: <LogoutOutlined />,
    label: '退出登录',
    danger: true,
  },
];

/**
 * Generate breadcrumb items from current path
 */
function getBreadcrumbItems(pathname: string): { title: string }[] {
  const pathSegments = pathname.split('/').filter(Boolean);

  const breadcrumbMap: Record<string, string> = {
    dashboard: '工作台',
    opportunities: '机会发现',
    subscriptions: '订阅管理',
    platforms: '平台监控',
  };

  const items = pathSegments.map((segment) => ({
    title: breadcrumbMap[segment] || segment,
  }));

  // Always add home breadcrumb
  return [{ title: '首页' }, ...items];
}

export default function MainLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  // Get active menu key from current path
  const activeKey = location.pathname.split('/')[1] || 'dashboard';

  /**
   * Handle menu item click
   */
  const handleMenuClick: MenuProps['onClick'] = ({ key }) => {
    const item = menuItems.find((item) => item.key === key);
    if (item) {
      navigate(item.path);
    }
  };

  /**
   * Handle user menu item click
   */
  const handleUserMenuClick: MenuProps['onClick'] = ({ key }) => {
    switch (key) {
      case 'profile':
        navigate('/profile');
        break;
      case 'settings':
        navigate('/settings');
        break;
      case 'logout':
        // Future: Call auth.logout() from api-client
        console.log('Logout clicked');
        navigate('/login');
        break;
    }
  };

  /**
   * Convert menu items to Ant Design Menu items format
   */
  const antMenuItems: MenuProps['items'] = menuItems.map((item) => ({
    key: item.key,
    icon: item.icon,
    label: item.label,
  }));

  return (
    <Layout style={{ minHeight: '100vh' }}>
      {/* Sidebar Navigation */}
      <Sider
        trigger={null}
        collapsible
        collapsed={collapsed}
        breakpoint="lg"
        onBreakpoint={(broken) => {
          // Auto-collapse on mobile
          if (broken) {
            setCollapsed(true);
          }
        }}
        style={{
          overflow: 'auto',
          height: '100vh',
          position: 'fixed',
          left: 0,
          top: 0,
          bottom: 0,
        }}
      >
        {/* Logo */}
        <div
          style={{
            height: '64px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            color: '#fff',
            fontSize: collapsed ? '14px' : '16px',
            fontWeight: 'bold',
            transition: 'font-size 0.2s',
          }}
        >
          {collapsed ? '投标' : '投标管理系统'}
        </div>

        {/* Navigation Menu */}
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[activeKey]}
          items={antMenuItems}
          onClick={handleMenuClick}
        />
      </Sider>

      {/* Main Content Area */}
      <Layout style={{ marginLeft: collapsed ? 80 : 200, transition: 'margin-left 0.2s' }}>
        {/* Header */}
        <Header style={{ padding: '0 16px', background: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          {/* Collapse Toggle */}
          <Button
            type="text"
            icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={() => setCollapsed(!collapsed)}
            style={{ fontSize: '16px', width: 64, height: 64 }}
          />

          {/* User Profile Dropdown */}
          <Dropdown menu={{ items: userMenuItems, onClick: handleUserMenuClick }} placement="bottomRight">
            <Space style={{ cursor: 'pointer' }}>
              <Avatar icon={<UserOutlined />} />
              <Text>Admin User</Text>
            </Space>
          </Dropdown>
        </Header>

        {/* Breadcrumb */}
        <div style={{ padding: '16px', background: '#fff', borderTop: '1px solid #f0f0f0' }}>
          <Breadcrumb items={getBreadcrumbItems(location.pathname)} />
        </div>

        {/* Content */}
        <Content style={{ margin: '24px 16px', padding: 24, background: '#fff', minHeight: 280 }}>
          <Outlet />
        </Content>

        {/* Footer */}
        <Footer style={{ textAlign: 'center', background: '#f0f0f0' }}>
          投标全流程管理系统 ©{new Date().getFullYear()} | v0.1.0
        </Footer>
      </Layout>
    </Layout>
  );
}
