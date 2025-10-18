import { ConfigProvider, Button, Typography, Flex } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import './App.css'

const { Title, Paragraph } = Typography

function App() {
  return (
    <ConfigProvider locale={zhCN}>
      <Flex
        vertical
        align="center"
        justify="center"
        style={{ minHeight: '100vh', padding: '24px' }}
      >
        <Title level={2}>投标全流程管理系统</Title>
        <Paragraph type="secondary">
          Bid Workflow Management System - Frontend Running
        </Paragraph>
        <Flex gap="middle" wrap="wrap">
          <Button type="primary" size="large">
            机会发现
          </Button>
          <Button size="large">订阅管理</Button>
          <Button size="large">平台监控</Button>
        </Flex>
        <Paragraph style={{ marginTop: '24px', textAlign: 'center' }}>
          ✅ React 18 + TypeScript 5 + Ant Design 5
          <br />
          ✅ Backend API: <a href="http://localhost:8000/health" target="_blank">http://localhost:8000/health</a>
        </Paragraph>
      </Flex>
    </ConfigProvider>
  )
}

export default App
