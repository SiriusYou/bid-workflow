/**
 * API Client Service
 *
 * Provides centralized HTTP client configuration with:
 * - Base URL and timeout configuration
 * - JWT authentication with auto token injection
 * - Request/response interceptors for error handling
 * - Automatic token refresh (future enhancement)
 * - Structured error responses matching backend ErrorResponse schema
 * - TypeScript types for request/response
 *
 * Usage:
 *   import { apiClient } from '@/services/api-client';
 *
 *   // GET request
 *   const response = await apiClient.get('/opportunities');
 *
 *   // POST request with auth
 *   const response = await apiClient.post('/tenders', data);
 *
 *   // Error handling
 *   try {
 *     const response = await apiClient.post('/tenders', data);
 *   } catch (error) {
 *     if (error.response?.status === 401) {
 *       // Handle unauthorized
 *     }
 *   }
 */

import axios, { AxiosInstance, AxiosError, AxiosResponse, InternalAxiosRequestConfig } from 'axios';

// API Configuration
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const API_TIMEOUT = 30000; // 30 seconds

// Token storage key
const TOKEN_STORAGE_KEY = 'bid_workflow_token';

/**
 * Error response structure from backend (matches ErrorResponse schema)
 */
export interface ApiErrorDetail {
  field?: string;
  message: string;
  code?: string;
}

export interface ApiErrorResponse {
  error: string;
  message: string;
  details?: ApiErrorDetail[];
  request_id?: string;
}

/**
 * Custom API error class with structured error information
 */
export class ApiError extends Error {
  public status: number;
  public errorCode: string;
  public details?: ApiErrorDetail[];
  public requestId?: string;

  constructor(
    status: number,
    errorCode: string,
    message: string,
    details?: ApiErrorDetail[],
    requestId?: string
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.errorCode = errorCode;
    this.details = details;
    this.requestId = requestId;
  }
}

/**
 * Create axios instance with base configuration
 */
const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: API_TIMEOUT,
  headers: {
    'Content-Type': 'application/json',
  },
});

/**
 * Request interceptor to inject JWT token
 */
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    // Get token from localStorage
    const token = localStorage.getItem(TOKEN_STORAGE_KEY);

    // Inject Authorization header if token exists
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    // Log request (development only)
    if (import.meta.env.DEV) {
      console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`, config.data || '');
    }

    return config;
  },
  (error) => {
    // Log request error
    console.error('[API] Request error:', error);
    return Promise.reject(error);
  }
);

/**
 * Response interceptor for error handling and logging
 */
apiClient.interceptors.response.use(
  (response: AxiosResponse) => {
    // Log successful response (development only)
    if (import.meta.env.DEV) {
      console.log(`[API] ${response.config.method?.toUpperCase()} ${response.config.url} - ${response.status}`, response.data);
    }

    return response;
  },
  (error: AxiosError<ApiErrorResponse>) => {
    // Log error response
    console.error('[API] Response error:', error);

    // Handle network errors (no response from server)
    if (!error.response) {
      const networkError = new ApiError(
        0,
        'NETWORK_ERROR',
        'Unable to connect to server. Please check your internet connection.',
      );
      return Promise.reject(networkError);
    }

    // Extract error information from response
    const status = error.response.status;
    const errorData = error.response.data;

    // Handle structured error responses from backend
    if (errorData && errorData.error) {
      const apiError = new ApiError(
        status,
        errorData.error,
        errorData.message,
        errorData.details,
        errorData.request_id
      );

      // Handle specific error codes
      if (status === 401) {
        // Unauthorized - clear token and redirect to login
        localStorage.removeItem(TOKEN_STORAGE_KEY);
        // Future: Trigger redirect to login page via event or router
        window.dispatchEvent(new CustomEvent('auth:unauthorized'));
      } else if (status === 403) {
        // Forbidden - insufficient permissions
        window.dispatchEvent(new CustomEvent('auth:forbidden'));
      }

      return Promise.reject(apiError);
    }

    // Handle unexpected error responses
    const genericError = new ApiError(
      status,
      'UNKNOWN_ERROR',
      error.message || 'An unexpected error occurred'
    );

    return Promise.reject(genericError);
  }
);

/**
 * Authentication helpers
 */
export const auth = {
  /**
   * Set JWT token in localStorage and axios headers
   */
  setToken(token: string): void {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  },

  /**
   * Get current JWT token from localStorage
   */
  getToken(): string | null {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  },

  /**
   * Remove JWT token from localStorage
   */
  removeToken(): void {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  },

  /**
   * Check if user is authenticated (has valid token)
   * Note: This only checks token existence, not validity
   * Server will validate token on protected routes
   */
  isAuthenticated(): boolean {
    return !!localStorage.getItem(TOKEN_STORAGE_KEY);
  },

  /**
   * Login with username and password
   */
  async login(username: string, password: string): Promise<{ access_token: string; token_type: string }> {
    // Use form data for OAuth2 password flow
    const formData = new FormData();
    formData.append('username', username);
    formData.append('password', password);

    const response = await apiClient.post<{ access_token: string; token_type: string }>(
      '/auth/login',
      formData,
      {
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
      }
    );

    // Store token
    this.setToken(response.data.access_token);

    return response.data;
  },

  /**
   * Logout (remove token)
   */
  logout(): void {
    this.removeToken();
    window.dispatchEvent(new CustomEvent('auth:logout'));
  },
};

/**
 * Pagination helpers
 */
export interface PaginationParams {
  page?: number;
  page_size?: number;
  limit?: number;
  offset?: number;
  cursor?: string;
}

export interface PaginationMeta {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface CursorMeta {
  next_cursor?: string;
  prev_cursor?: string;
  count: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  meta: PaginationMeta;
}

export interface CursorPaginatedResponse<T> {
  items: T[];
  meta: CursorMeta;
}

/**
 * Health check helper
 */
export interface HealthCheckResponse {
  status: string;
  timestamp: string;
  version: string;
  database: string;
  redis: string;
}

export const healthCheck = async (): Promise<HealthCheckResponse> => {
  const response = await apiClient.get<HealthCheckResponse>('/health');
  return response.data;
};

/**
 * Export configured axios instance as default
 */
export default apiClient;

/**
 * Type-safe API client factory (future enhancement)
 *
 * This allows creating typed API clients for specific resources:
 *
 * Example:
 *   const tenderApi = createApiClient<Tender>('/tenders');
 *   const tenders = await tenderApi.getAll();
 *   const tender = await tenderApi.getById('uuid');
 *   await tenderApi.create(data);
 *   await tenderApi.update('uuid', data);
 *   await tenderApi.delete('uuid');
 */
export function createApiClient<T>(baseUrl: string) {
  return {
    async getAll(params?: Record<string, any>): Promise<T[]> {
      const response = await apiClient.get<T[]>(baseUrl, { params });
      return response.data;
    },

    async getAllPaginated(params?: PaginationParams): Promise<PaginatedResponse<T>> {
      const response = await apiClient.get<PaginatedResponse<T>>(baseUrl, { params });
      return response.data;
    },

    async getById(id: string): Promise<T> {
      const response = await apiClient.get<T>(`${baseUrl}/${id}`);
      return response.data;
    },

    async create(data: Partial<T>): Promise<T> {
      const response = await apiClient.post<T>(baseUrl, data);
      return response.data;
    },

    async update(id: string, data: Partial<T>): Promise<T> {
      const response = await apiClient.put<T>(`${baseUrl}/${id}`, data);
      return response.data;
    },

    async patch(id: string, data: Partial<T>): Promise<T> {
      const response = await apiClient.patch<T>(`${baseUrl}/${id}`, data);
      return response.data;
    },

    async delete(id: string): Promise<void> {
      await apiClient.delete(`${baseUrl}/${id}`);
    },
  };
}
