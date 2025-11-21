/**
 * Opportunity Dashboard Page
 *
 * User Story 5: View Opportunity Dashboard (Priority: P2)
 *
 * Features (T088-T090):
 * - T088: Main listing page with OpportunityTable integration
 * - T089: Keyword search with debounce (FR-019)
 * - T090: Platform/status/date range filters (FR-020)
 *
 * Functionality:
 * - Display opportunities in paginated table
 * - Chinese keyword search with 300ms debounce
 * - Multi-filter support (platform, status, budget, date range)
 * - Real-time filter state management
 * - Performance: <200ms API response time (constitution requirement)
 */

import { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Typography,
  Card,
  Input,
  Select,
  DatePicker,
  InputNumber,
  Space,
  Button,
  Row,
  Col,
  message,
} from 'antd';
import { SearchOutlined, FilterOutlined, ReloadOutlined } from '@ant-design/icons';
import { Dayjs } from 'dayjs';
import dayjs from 'dayjs';
import OpportunityTable from '../../components/OpportunityTable';
import ConversionModal from '../../components/ConversionModal';
import {
  opportunityService,
  OpportunityFilters,
  OpportunityListResponse,
  OpportunitySummary,
} from '../../services/opportunityService';

const { Title } = Typography;
const { RangePicker } = DatePicker;
const { Option } = Select;

/**
 * Platform options for filter dropdown
 */
const PLATFORM_OPTIONS = [
  { value: 'ccgp_central', label: '中国政府采购网' },
  { value: 'shanghai_zfcg', label: '上海政府采购网' },
  { value: 'guangdong_zfcg', label: '广东政府采购网' },
  { value: 'beijing_ggzy', label: '北京公共资源交易平台' },
];

/**
 * Status options for filter dropdown
 */
const STATUS_OPTIONS = [
  { value: 'active', label: '有效' },
  { value: 'inactive', label: '已失效' },
  { value: 'converted', label: '已转换' },
  { value: 'validation_failed', label: '验证失败' },
];

/**
 * T090b: Validation status filter options (FR-031)
 * Separate filter for validation success/failure independent of opportunity status
 */
const VALIDATION_STATUS_OPTIONS = [
  { value: 'all', label: '全部' },
  { value: 'valid', label: '验证通过' },
  { value: 'failed', label: '验证失败' },
];

export default function OpportunityDashboard() {
  // T090b: URL search params for deep linking and state persistence
  const [searchParams, setSearchParams] = useSearchParams();

  // State for opportunity data
  const [data, setData] = useState<OpportunityListResponse>({
    items: [],
    meta: { total: 0, page: 1, limit: 20, pages: 0 },
  });
  const [loading, setLoading] = useState<boolean>(false);

  // Filter state (T089, T090, T090b) - initialized from URL params
  const [keyword, setKeyword] = useState<string>('');
  const [platform, setPlatform] = useState<string | undefined>(undefined);
  const [status, setStatus] = useState<string | undefined>(undefined);
  const [validationStatus, setValidationStatus] = useState<string>('all'); // T090b: FR-031 validation filter with URL sync
  const [budgetMin, setBudgetMin] = useState<number | undefined>(undefined);
  const [budgetMax, setBudgetMax] = useState<number | undefined>(undefined);
  const [dateRange, setDateRange] = useState<[Dayjs | null, Dayjs | null] | null>(null);

  // Pagination state
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(20);

  // Debounce timer for keyword search (T089)
  const [debounceTimer, setDebounceTimer] = useState<ReturnType<typeof setTimeout> | null>(null);

  // Conversion modal state (T097, T098)
  const [showConversionModal, setShowConversionModal] = useState<boolean>(false);
  const [selectedOpportunity, setSelectedOpportunity] = useState<OpportunitySummary | null>(null);
  const [converting, setConverting] = useState<boolean>(false);

  /**
   * Bi-directional URL sync: Read URL params and update state
   * Handles browser back/forward navigation and external deep links
   *
   * FIX: Codex Medium Issue - URL changes now sync back to state
   * FIX: Codex Low Issue - Single-ended date filters now supported
   */
  useEffect(() => {
    // Read URL params
    const urlKeyword = searchParams.get('keyword') || '';
    const urlPlatform = searchParams.get('platform') || undefined;
    const urlStatus = searchParams.get('status') || undefined;
    const urlValidationStatus = searchParams.get('validation_status') || 'all';
    const urlBudgetMin = searchParams.get('budget_min') ? Number(searchParams.get('budget_min')) : undefined;
    const urlBudgetMax = searchParams.get('budget_max') ? Number(searchParams.get('budget_max')) : undefined;
    const urlPage = searchParams.get('page') ? Number(searchParams.get('page')) : 1;
    const urlPageSize = searchParams.get('limit') ? Number(searchParams.get('limit')) : 20;

    // Handle date range - support single-ended dates (FIX: Codex Low Issue)
    const dateFrom = searchParams.get('date_from');
    const dateTo = searchParams.get('date_to');
    let urlDateRange: [Dayjs | null, Dayjs | null] | null = null;

    if (dateFrom || dateTo) {
      // Support single-ended date filters
      urlDateRange = [
        dateFrom ? dayjs(dateFrom) : null,
        dateTo ? dayjs(dateTo) : null
      ];
    }

    // Update state from URL (only if different to avoid infinite loops)
    if (keyword !== urlKeyword) setKeyword(urlKeyword);
    if (platform !== urlPlatform) setPlatform(urlPlatform);
    if (status !== urlStatus) setStatus(urlStatus);
    if (validationStatus !== urlValidationStatus) setValidationStatus(urlValidationStatus);
    if (budgetMin !== urlBudgetMin) setBudgetMin(urlBudgetMin);
    if (budgetMax !== urlBudgetMax) setBudgetMax(urlBudgetMax);
    if (page !== urlPage) setPage(urlPage);
    if (pageSize !== urlPageSize) setPageSize(urlPageSize);

    // Date range comparison requires special handling
    const currentDateFrom = dateRange?.[0]?.format('YYYY-MM-DD');
    const currentDateTo = dateRange?.[1]?.format('YYYY-MM-DD');
    const urlDateFrom = urlDateRange?.[0]?.format('YYYY-MM-DD');
    const urlDateTo = urlDateRange?.[1]?.format('YYYY-MM-DD');

    if (currentDateFrom !== urlDateFrom || currentDateTo !== urlDateTo) {
      setDateRange(urlDateRange);
    }
  }, [searchParams]); // Only depend on searchParams to sync URL → state

  /**
   * Sync filter state to URL query parameters
   * Write state changes back to URL for deep linking
   */
  useEffect(() => {
    const params = new URLSearchParams();

    // Only add non-default/non-empty values to keep URL clean
    if (keyword) params.set('keyword', keyword);
    if (platform) params.set('platform', platform);
    if (status) params.set('status', status);
    if (validationStatus && validationStatus !== 'all') params.set('validation_status', validationStatus);
    if (budgetMin !== undefined) params.set('budget_min', budgetMin.toString());
    if (budgetMax !== undefined) params.set('budget_max', budgetMax.toString());

    // Support single-ended date filters (FIX: Codex Low Issue)
    if (dateRange) {
      if (dateRange[0]) params.set('date_from', dateRange[0].format('YYYY-MM-DD'));
      if (dateRange[1]) params.set('date_to', dateRange[1].format('YYYY-MM-DD'));
    }

    if (page !== 1) params.set('page', page.toString());
    if (pageSize !== 20) params.set('limit', pageSize.toString());

    setSearchParams(params, { replace: true });
  }, [keyword, platform, status, validationStatus, budgetMin, budgetMax, dateRange, page, pageSize, setSearchParams]);

  /**
   * Fetch opportunities with current filters
   */
  const fetchOpportunities = useCallback(async () => {
    setLoading(true);

    try {
      // Build filter object (FR-019, FR-020)
      const filters: OpportunityFilters = {
        page,
        limit: pageSize,
      };

      // Apply keyword filter (FR-019)
      if (keyword.trim()) {
        filters.keyword = keyword.trim();
      }

      // Apply categorical filters (FR-020)
      if (platform) {
        filters.platform = platform;
      }

      if (status) {
        filters.status = status as any;
      }

      // T090b: Apply validation status filter (FR-031)
      if (validationStatus && validationStatus !== 'all') {
        filters.validation_status = validationStatus as 'valid' | 'failed';
      }

      // Apply budget range filter (FR-020)
      if (budgetMin != null) {
        filters.budget_min = budgetMin;
      }

      if (budgetMax != null) {
        filters.budget_max = budgetMax;
      }

      // Apply date range filter (FR-020) - support single-ended dates
      if (dateRange) {
        if (dateRange[0]) filters.date_from = dateRange[0].format('YYYY-MM-DD');
        if (dateRange[1]) filters.date_to = dateRange[1].format('YYYY-MM-DD');
      }

      const response = await opportunityService.listOpportunities(filters);
      setData(response);
    } catch (error: any) {
      console.error('Failed to fetch opportunities:', error);

      if (error.response?.status === 422) {
        message.error('筛选条件无效,请检查输入');
      } else {
        message.error('加载机会列表失败,请重试');
      }
    } finally {
      setLoading(false);
    }
  }, [keyword, platform, status, validationStatus, budgetMin, budgetMax, dateRange, page, pageSize]);

  /**
   * T089: Debounced keyword search handler
   * Delays API call by 300ms to reduce unnecessary requests while typing
   */
  const handleKeywordChange = (value: string) => {
    setKeyword(value);

    // Clear existing timer
    if (debounceTimer) {
      clearTimeout(debounceTimer);
    }

    // Set new timer for debounced search (300ms)
    const timer = setTimeout(() => {
      setPage(1); // Reset to first page on new search
      // fetchOpportunities will be triggered by useEffect
    }, 300);

    setDebounceTimer(timer);
  };

  /**
   * Handle filter changes
   */
  const handleFilterChange = () => {
    setPage(1); // Reset to first page when filters change
    // fetchOpportunities will be triggered by useEffect
  };

  /**
   * Handle pagination changes
   */
  const handlePageChange = (newPage: number, newPageSize: number) => {
    setPage(newPage);
    setPageSize(newPageSize);
  };

  /**
   * Reset all filters
   */
  const handleResetFilters = () => {
    setKeyword('');
    setPlatform(undefined);
    setStatus(undefined);
    setValidationStatus('all'); // T090b: Reset validation filter
    setBudgetMin(undefined);
    setBudgetMax(undefined);
    setDateRange(null);
    setPage(1);
  };

  /**
   * Handle row click (navigate to detail view - future enhancement)
   */
  const handleRowClick = (opportunity: OpportunitySummary) => {
    console.log('Clicked opportunity:', opportunity.id);
    // TODO: Navigate to detail view when implemented
    // router.push(`/opportunities/${opportunity.id}`);
  };

  /**
   * T097: Handle conversion button click
   * Opens ConversionModal with selected opportunity
   */
  const handleConvert = (opportunity: OpportunitySummary) => {
    setSelectedOpportunity(opportunity);
    setShowConversionModal(true);
  };

  /**
   * T098: Handle conversion confirmation
   * Calls API to convert opportunity to tender
   */
  const handleConversionConfirm = async (projectName?: string) => {
    if (!selectedOpportunity) return;

    setConverting(true);

    try {
      const response = await opportunityService.convertOpportunity(
        selectedOpportunity.id,
        { project_name: projectName }
      );

      message.success(
        `机会已成功转换为投标项目 #${response.tender_id}`
      );

      // Close modal
      setShowConversionModal(false);
      setSelectedOpportunity(null);

      // Refresh opportunities list to show updated status
      await fetchOpportunities();
    } catch (error: any) {
      // Error handling is done in ConversionModal
      throw error; // Re-throw to let modal handle it
    } finally {
      setConverting(false);
    }
  };

  /**
   * Handle conversion modal cancel
   */
  const handleConversionCancel = () => {
    setShowConversionModal(false);
    setSelectedOpportunity(null);
  };

  /**
   * Fetch opportunities when filters or pagination changes
   */
  useEffect(() => {
    fetchOpportunities();
  }, [fetchOpportunities]);

  /**
   * Cleanup debounce timer on unmount
   */
  useEffect(() => {
    return () => {
      if (debounceTimer) {
        clearTimeout(debounceTimer);
      }
    };
  }, [debounceTimer]);

  return (
    <div>
      {/* Page Header */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: 16,
        }}
      >
        <Title level={2}>招标机会</Title>
        <Button icon={<ReloadOutlined />} onClick={fetchOpportunities}>
          刷新
        </Button>
      </div>

      {/* Search and Filters Card (T089, T090) */}
      <Card style={{ marginBottom: 16 }}>
        <Space direction="vertical" size="middle" style={{ width: '100%' }}>
          {/* T089: Keyword Search with Debounce */}
          <Row gutter={16}>
            <Col span={24}>
              <Input
                prefix={<SearchOutlined />}
                placeholder="搜索标题或发布机构 (支持中文)"
                value={keyword}
                onChange={(e) => handleKeywordChange(e.target.value)}
                allowClear
                size="large"
              />
            </Col>
          </Row>

          {/* T090: Multi-Filter Controls */}
          <Row gutter={16}>
            <Col xs={24} sm={12} md={6}>
              <Select
                placeholder="来源平台"
                value={platform}
                onChange={(value) => {
                  setPlatform(value);
                  handleFilterChange();
                }}
                allowClear
                style={{ width: '100%' }}
              >
                {PLATFORM_OPTIONS.map((option) => (
                  <Option key={option.value} value={option.value}>
                    {option.label}
                  </Option>
                ))}
              </Select>
            </Col>

            <Col xs={24} sm={12} md={6}>
              <Select
                placeholder="机会状态"
                value={status}
                onChange={(value) => {
                  setStatus(value);
                  handleFilterChange();
                }}
                allowClear
                style={{ width: '100%' }}
              >
                {STATUS_OPTIONS.map((option) => (
                  <Option key={option.value} value={option.value}>
                    {option.label}
                  </Option>
                ))}
              </Select>
            </Col>

            <Col xs={24} sm={12} md={6}>
              <Select
                placeholder="验证状态"
                value={validationStatus}
                onChange={(value) => {
                  setValidationStatus(value);
                  handleFilterChange();
                }}
                style={{ width: '100%' }}
              >
                {VALIDATION_STATUS_OPTIONS.map((option) => (
                  <Option key={option.value} value={option.value}>
                    {option.label}
                  </Option>
                ))}
              </Select>
            </Col>

            <Col xs={24} sm={12} md={6}>
              <Space.Compact style={{ width: '100%' }}>
                <InputNumber
                  placeholder="最低预算 (万元)"
                  value={budgetMin ? budgetMin / 10000 : undefined}
                  onChange={(value) => {
                    setBudgetMin(value ? value * 10000 : undefined);
                    handleFilterChange();
                  }}
                  min={0}
                  style={{ width: '50%' }}
                />
                <InputNumber
                  placeholder="最高预算 (万元)"
                  value={budgetMax ? budgetMax / 10000 : undefined}
                  onChange={(value) => {
                    setBudgetMax(value ? value * 10000 : undefined);
                    handleFilterChange();
                  }}
                  min={0}
                  style={{ width: '50%' }}
                />
              </Space.Compact>
            </Col>

            <Col xs={24} sm={12} md={6}>
              <RangePicker
                placeholder={['发布开始日期', '发布结束日期']}
                value={dateRange}
                onChange={(dates) => {
                  setDateRange(dates as [Dayjs | null, Dayjs | null] | null);
                  handleFilterChange();
                }}
                format="YYYY-MM-DD"
                style={{ width: '100%' }}
              />
            </Col>
          </Row>

          {/* Filter Actions */}
          <Row>
            <Col>
              <Space>
                <Button
                  type="primary"
                  icon={<FilterOutlined />}
                  onClick={fetchOpportunities}
                >
                  应用筛选
                </Button>
                <Button onClick={handleResetFilters}>重置筛选</Button>
              </Space>
            </Col>
          </Row>
        </Space>
      </Card>

      {/* Opportunity Table (T088) */}
      <Card>
        <OpportunityTable
          opportunities={data.items}
          meta={data.meta}
          loading={loading}
          onPageChange={handlePageChange}
          onRowClick={handleRowClick}
          onConvert={handleConvert}
          canConvert={true}
        />
      </Card>

      {/* T098: Conversion Modal */}
      <ConversionModal
        visible={showConversionModal}
        opportunity={selectedOpportunity}
        loading={converting}
        onConfirm={handleConversionConfirm}
        onCancel={handleConversionCancel}
      />
    </div>
  );
}
