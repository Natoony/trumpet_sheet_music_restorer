import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from 'axios'
import { getAuthStore } from '../store'

const API_BASE = import.meta.env.VITE_API_URL || '/api/v1'

class ApiClient {
  private client: AxiosInstance
  private refreshPromise: Promise<string> | null = null

  constructor() {
    this.client = axios.create({
      baseURL: API_BASE,
      headers: {
        'Content-Type': 'application/json',
      },
      withCredentials: true,
    })

    this.client.interceptors.request.use(
      (config: InternalAxiosRequestConfig) => {
        const token = getAuthStore().accessToken
        if (token && config.headers) {
          config.headers.Authorization = `Bearer ${token}`
        }
        return config
      },
      (error) => Promise.reject(error)
    )

    this.client.interceptors.response.use(
      (response) => response,
      async (error: AxiosError) => {
        const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean }

        if (error.response?.status === 401 && !originalRequest._retry) {
          originalRequest._retry = true

          try {
            const newToken = await this.refreshAccessToken()
            if (originalRequest.headers) {
              originalRequest.headers.Authorization = `Bearer ${newToken}`
            }
            return this.client(originalRequest)
          } catch {
            getAuthStore().logout()
            window.location.href = '/login'
            return Promise.reject(error)
          }
        }

        return Promise.reject(error)
      }
    )
  }

  private async refreshAccessToken(): Promise<string> {
    if (this.refreshPromise) {
      return this.refreshPromise
    }

    this.refreshPromise = (async () => {
      const response = await this.client.post('/auth/refresh')
      const { access_token } = response.data
      getAuthStore().setTokens(access_token, response.data.refresh_token)
      return access_token
    })()

    try {
      return await this.refreshPromise
    } finally {
      this.refreshPromise = null
    }
  }

  // Auth
  async login(email: string, password: string, rememberMe = false) {
    const response = await this.client.post('/auth/login', { email, password, remember_me: rememberMe })
    return response.data
  }

  async register(data: { email: string; password: string; full_name?: string }) {
    const response = await this.client.post('/auth/register', data)
    return response.data
  }

  async logout() {
    await this.client.post('/auth/logout')
  }

  async getProfile() {
    const response = await this.client.get('/users/me')
    return response.data
  }

  async updateProfile(data: { full_name?: string; avatar_url?: string }) {
    const response = await this.client.patch('/users/me', data)
    return response.data
  }

  async requestPasswordReset(email: string) {
    await this.client.post('/auth/forgot-password', { email })
  }

  async resetPassword(token: string, newPassword: string) {
    await this.client.post('/auth/reset-password', { token, new_password: newPassword })
  }

  async verifyEmail(token: string) {
    await this.client.post('/auth/verify-email', { token })
  }

  async resendVerification() {
    await this.client.post('/auth/resend-verification')
  }

  // API Keys
  async listApiKeys() {
    const response = await this.client.get('/auth/api-keys')
    return response.data
  }

  async createApiKey(data: { name: string; scopes: string[]; expires_in_days?: number }) {
    const response = await this.client.post('/auth/api-keys', data)
    return response.data
  }

  async revokeApiKey(keyId: number) {
    await this.client.delete(`/auth/api-keys/${keyId}`)
  }

  // Jobs
  async createJob(formData: FormData) {
    const response = await this.client.post('/jobs', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return response.data
  }

  async listJobs(params?: {
    status?: string
    job_type?: string
    limit?: number
    offset?: number
    sort_by?: string
    sort_order?: string
  }) {
    const response = await this.client.get('/jobs', { params })
    return response.data
  }

  async getJob(jobId: string) {
    const response = await this.client.get(`/jobs/${jobId}`)
    return response.data
  }

  async cancelJob(jobId: string) {
    const response = await this.client.post(`/jobs/${jobId}/cancel`)
    return response.data
  }

  async getPdfDownloadUrl(jobId: string) {
    const response = await this.client.get(`/jobs/${jobId}/download/pdf`)
    return response.data
  }

  async getXmlDownloadUrl(jobId: string) {
    const response = await this.client.get(`/jobs/${jobId}/download/xml`)
    return response.data
  }

  // Library
  async listLibrary(params?: {
    folder_id?: string
    search?: string
    limit?: number
    offset?: number
  }) {
    const response = await this.client.get('/library', { params })
    return response.data
  }

  async getLibraryItem(jobId: string) {
    const response = await this.client.get(`/library/${jobId}`)
    return response.data
  }

  async deleteLibraryItem(jobId: string) {
    await this.client.delete(`/library/${jobId}`)
  }

  async listFolders() {
    const response = await this.client.get('/library/folders')
    return response.data
  }

  async createFolder(data: { name: string; parent_id?: string }) {
    const response = await this.client.post('/library/folders', data)
    return response.data
  }

  async updateFolder(folderId: string, data: { name?: string; parent_id?: string }) {
    const response = await this.client.patch(`/library/folders/${folderId}`, data)
    return response.data
  }

  async deleteFolder(folderId: string) {
    await this.client.delete(`/library/folders/${folderId}`)
  }

  async addTags(jobId: string, tags: string[]) {
    await this.client.post(`/library/${jobId}/tags`, { tags })
  }

  async removeTag(jobId: string, tag: string) {
    await this.client.delete(`/library/${jobId}/tags/${tag}`)
  }

  // Subscription
  async getSubscription() {
    const response = await this.client.get('/users/me/subscription')
    return response.data
  }

  async cancelSubscription() {
    await this.client.post('/users/me/subscription/cancel')
  }

  // Health
  async healthCheck() {
    const response = await this.client.get('/healthz')
    return response.data
  }
}

export const api = new ApiClient()

// Type definitions matching backend schemas
export interface JobCreate {
  job_type: 'image' | 'audio' | 'hybrid'
  options: Record<string, unknown>
}

export interface JobResponse {
  id: string
  job_type: 'image' | 'audio' | 'hybrid'
  status: 'pending' | 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled'
  original_filename: string
  progress: number
  current_step: string | null
  page_count: number | null
  duration_seconds: number | null
  created_at: string
  completed_at: string | null
  error_message: string | null
}

export interface JobDetail extends JobResponse {
  options: Record<string, unknown>
  original_file_size: number
  original_content_type: string
  steps_completed: string[]
  logs: string[]
  output_pdf_url: string | null
  output_xml_url: string | null
  omr_engine_used: string | null
  audio_engine_used: string | null
}

export interface JobListResponse {
  items: JobResponse[]
  total: number
  limit: number
  offset: number
}

export interface JobListParams {
  status?: 'pending' | 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled'
  job_type?: 'image' | 'audio' | 'hybrid'
  limit?: number
  offset?: number
  sort_by?: 'created_at' | 'updated_at' | 'completed_at'
  sort_order?: 'asc' | 'desc'
}

export interface JobProgressUpdate {
  job_id: string
  status: 'pending' | 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled'
  progress: number
  current_step: string | null
  steps_completed: string[]
  logs: string[]
  error_message: string | null
}

export interface UserProfile {
  id: number
  email: string
  full_name: string | null
  avatar_url: string | null
  tier: 'free' | 'pro' | 'team' | 'enterprise'
  is_active: boolean
  is_verified: boolean
  created_at: string
  last_login_at: string | null
  usage_today: number
  usage_limit: number
  subscription_expires_at: string | null
  api_keys_count: number
}

export interface LibraryItem {
  job_id: string
  title: string
  composer: string | null
  created_at: string
  pdf_url: string | null
  xml_url: string | null
  page_count: number | null
  duration_seconds: number | null
  tags: string[]
  folder_id: string | null
}

export interface LibraryListResponse {
  items: LibraryItem[]
  total: number
  limit: number
  offset: number
}

export interface FolderResponse {
  id: string
  name: string
  parent_id: string | null
  created_at: string
  item_count: number
}

export interface ApiKeyResponse {
  id: number
  name: string
  key_prefix: string
  scopes: string[]
  expires_at: string | null
  last_used_at: string | null
  created_at: string
  revoked_at: string | null
}

export interface ApiKeyCreated extends ApiKeyResponse {
  key: string
}

export interface SubscriptionInfo {
  tier: 'free' | 'pro' | 'team' | 'enterprise'
  stripe_customer_id: string | null
  stripe_subscription_id: string | null
  expires_at: string | null
  cancel_at_period_end: boolean
}