/**
 * App Component
 *
 * Main application entry point with:
 * - React Router configuration
 * - Ant Design ConfigProvider (Chinese locale)
 * - Main layout and route structure
 * - Protected route handling (future)
 *
 * Route Structure:
 * / → Dashboard
 * /opportunities → Opportunities list
 * /subscriptions → Subscriptions management
 * /platforms → Platform monitoring
 */

import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import './App.css';

// Layouts
import MainLayout from './layouts/MainLayout';

// Pages
import DashboardPage from './pages/dashboard/DashboardPage';
import OpportunitiesPage from './pages/opportunities/OpportunitiesPage';
import SubscriptionsPage from './pages/subscriptions/SubscriptionsPage';
import PlatformsPage from './pages/platforms/PlatformsPage';

function App() {
  return (
    <ConfigProvider locale={zhCN}>
      <BrowserRouter>
        <Routes>
          {/* Main Layout with Nested Routes */}
          <Route path="/" element={<MainLayout />}>
            {/* Default route redirects to dashboard */}
            <Route index element={<Navigate to="/dashboard" replace />} />

            {/* Dashboard */}
            <Route path="dashboard" element={<DashboardPage />} />

            {/* Opportunities */}
            <Route path="opportunities" element={<OpportunitiesPage />} />

            {/* Subscriptions */}
            <Route path="subscriptions" element={<SubscriptionsPage />} />

            {/* Platforms */}
            <Route path="platforms" element={<PlatformsPage />} />

            {/* Catch-all route (404 - future) */}
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ConfigProvider>
  );
}

export default App;
