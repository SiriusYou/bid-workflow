/**
 * Opportunity API Service
 *
 * Handles all opportunity-related API calls:
 * - List opportunities with search and filters
 * - Get opportunity detail
 * - Get validation errors
 * - Search with Chinese keyword support (FR-019)
 * - Multi-filter queries (FR-020)
 *
 * Base URL: /api/v1/opportunities
 */

import axios, { AxiosInstance } from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

// Types matching backend Pydantic schemas

/**
 * Opportunity summary for list view
 */
export interface OpportunitySummary {
  id: string;
  source_platform: string;
  tender_title: string;
  publishing_agency: string;
  publication_date: string; // ISO 8601 datetime
  budget_min?: number | null;
  budget_max?: number | null;
  budget_currency: string;
  status: 'active' | 'inactive' | 'converted' | 'validation_failed';
  match_score?: number | null; // Relevance score for keyword searches
  converted_to_tender_id?: number | null; // T099: Link to converted bid project (FR-023)
  procurement_category?: string | null; // Added for consistency with backend
  region?: string | null; // Added for consistency with backend
  deadline?: string | null; // ISO 8601 datetime - added for ConversionModal
  opportunity_url?: string; // Added for ConversionModal
}

/**
 * Full opportunity detail
 */
export interface OpportunityDetail {
  id: string;
  source_platform: string;
  tender_title: string;
  publishing_agency: string;
  publication_date: string;
  opportunity_url: string;
  notice_content?: string | null;
  budget_min?: number | null;
  budget_max?: number | null;
  budget_currency: string;
  contact_person?: string | null;
  contact_phone?: string | null;
  project_location?: string | null;
  status: 'active' | 'inactive' | 'converted' | 'validation_failed';
  validation_errors?: string[] | null;
  match_score?: number | null;
  created_at: string;
  updated_at: string;
}

/**
 * Pagination metadata
 */
export interface PaginationMeta {
  total: number;
  page: number;
  limit: number;
  pages: number;
}

/**
 * Opportunity list response with pagination
 */
export interface OpportunityListResponse {
  items: OpportunitySummary[];
  meta: PaginationMeta;
}

/**
 * Validation errors response
 */
export interface ValidationErrorsResponse {
  validation_errors: string[] | null;
}

/**
 * Conversion request payload (T095)
 */
export interface ConversionRequest {
  project_name?: string; // Optional custom project name (defaults to tender_title)
}

/**
 * Conversion response (FR-022)
 */
export interface ConversionResponse {
  opportunity_id: string;
  tender_id: number;
  status: 'converted';
  created_at: string; // ISO 8601 datetime
  metadata_copied: {
    title: string;
    agency: string;
    budget_range: [number | null, number | null];
    category: string | null;
    region: string | null;
    deadline: string | null;
    source_url: string;
  };
}

/**
 * Search and filter parameters (FR-019, FR-020, FR-031)
 */
export interface OpportunityFilters {
  keyword?: string; // Full-text search (Chinese supported)
  platform?: string; // ccgp_central, shanghai_zfcg, guangdong_zfcg, beijing_ggzy
  status?: 'active' | 'inactive' | 'converted' | 'validation_failed';
  validation_status?: 'valid' | 'failed'; // T090b: Filter by validation success/failure (FR-031)
  budget_min?: number; // Minimum budget threshold (CNY)
  budget_max?: number; // Maximum budget threshold (CNY)
  date_from?: string; // ISO 8601 date (YYYY-MM-DD)
  date_to?: string; // ISO 8601 date (YYYY-MM-DD)
  page?: number; // Page number (1-indexed, default: 1)
  limit?: number; // Results per page (default: 20, max: 100)
}

class OpportunityService {
  private client: AxiosInstance;

  constructor() {
    this.client = axios.create({
      baseURL: `${API_BASE_URL}/api/v1`,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    // TODO: Add auth interceptor for JWT tokens when authentication is implemented
  }

  /**
   * List opportunities with optional search and filters (FR-019, FR-020)
   *
   * Supports:
   * - Chinese keyword search in tender_title and publishing_agency
   * - Platform filtering (ccgp_central, shanghai_zfcg, etc.)
   * - Status filtering (active, inactive, converted, validation_failed)
   * - Budget range filtering (overlap matching)
   * - Date range filtering (publication_date)
   * - Pagination
   *
   * Performance: <200ms API response time (constitution requirement)
   */
  async listOpportunities(filters?: OpportunityFilters): Promise<OpportunityListResponse> {
    const response = await this.client.get<OpportunityListResponse>('/opportunities', {
      params: filters,
    });
    return response.data;
  }

  /**
   * Get opportunity detail by ID
   *
   * @param id - Opportunity UUID
   * @returns Full opportunity information
   * @throws 404 if opportunity not found
   */
  async getOpportunity(id: string): Promise<OpportunityDetail> {
    const response = await this.client.get<OpportunityDetail>(`/opportunities/${id}`);
    return response.data;
  }

  /**
   * Get validation errors for opportunity
   *
   * Returns validation error codes for opportunities with status=validation_failed.
   * Returns empty list for opportunities with no validation errors.
   *
   * @param id - Opportunity UUID
   * @returns List of validation error codes (or null)
   * @throws 404 if opportunity not found
   */
  async getValidationErrors(id: string): Promise<ValidationErrorsResponse> {
    const response = await this.client.get<ValidationErrorsResponse>(
      `/opportunities/${id}/validation-errors`
    );
    return response.data;
  }

  /**
   * Search opportunities by keyword (FR-019)
   *
   * Convenience method for keyword-only search.
   * Uses Chinese-supported full-text search with relevance scoring.
   *
   * @param keyword - Search keyword (Chinese supported)
   * @param page - Page number (default: 1)
   * @param limit - Results per page (default: 20)
   * @returns Opportunities sorted by relevance (match_score DESC) then date
   */
  async searchByKeyword(
    keyword: string,
    page: number = 1,
    limit: number = 20
  ): Promise<OpportunityListResponse> {
    return this.listOpportunities({ keyword, page, limit });
  }

  /**
   * Filter opportunities by platform
   *
   * @param platform - Platform code (ccgp_central, shanghai_zfcg, etc.)
   * @param page - Page number (default: 1)
   * @param limit - Results per page (default: 20)
   */
  async filterByPlatform(
    platform: string,
    page: number = 1,
    limit: number = 20
  ): Promise<OpportunityListResponse> {
    return this.listOpportunities({ platform, page, limit });
  }

  /**
   * Filter opportunities by status
   *
   * @param status - Opportunity status
   * @param page - Page number (default: 1)
   * @param limit - Results per page (default: 20)
   */
  async filterByStatus(
    status: 'active' | 'inactive' | 'converted' | 'validation_failed',
    page: number = 1,
    limit: number = 20
  ): Promise<OpportunityListResponse> {
    return this.listOpportunities({ status, page, limit });
  }

  /**
   * Filter opportunities by budget range (FR-020)
   *
   * Returns opportunities where their budget range overlaps with the filter range.
   *
   * @param budget_min - Minimum budget threshold (CNY)
   * @param budget_max - Maximum budget threshold (CNY)
   * @param page - Page number (default: 1)
   * @param limit - Results per page (default: 20)
   */
  async filterByBudget(
    budget_min?: number,
    budget_max?: number,
    page: number = 1,
    limit: number = 20
  ): Promise<OpportunityListResponse> {
    return this.listOpportunities({ budget_min, budget_max, page, limit });
  }

  /**
   * Filter opportunities by publication date range (FR-020)
   *
   * @param date_from - Start date (ISO 8601, YYYY-MM-DD, inclusive)
   * @param date_to - End date (ISO 8601, YYYY-MM-DD, inclusive)
   * @param page - Page number (default: 1)
   * @param limit - Results per page (default: 20)
   */
  async filterByDateRange(
    date_from?: string,
    date_to?: string,
    page: number = 1,
    limit: number = 20
  ): Promise<OpportunityListResponse> {
    return this.listOpportunities({ date_from, date_to, page, limit });
  }

  /**
   * Convert opportunity to bid project (T095, FR-022)
   *
   * Creates new tender with metadata copied from opportunity.
   * Requires BidManager or Admin role (enforced by backend).
   *
   * @param id - Opportunity UUID
   * @param request - Optional conversion request with custom project name
   * @returns Conversion response with tender ID and metadata
   * @throws 404 if opportunity not found
   * @throws 409 if opportunity already converted
   * @throws 400 if opportunity status prevents conversion
   */
  async convertOpportunity(
    id: string,
    request: ConversionRequest = {}
  ): Promise<ConversionResponse> {
    const response = await this.client.post<ConversionResponse>(
      `/opportunities/${id}/convert`,
      request
    );
    return response.data;
  }
}

// Export singleton instance
export const opportunityService = new OpportunityService();
export default opportunityService;
