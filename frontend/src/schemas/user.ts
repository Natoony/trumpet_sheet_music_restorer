/** User-related TypeScript types matching backend schemas */

export type SubscriptionTier = 'free' | 'pro' | 'team' | 'enterprise'

export interface UserBase {
  email: string
  full_name?: string
}

export interface UserCreate extends UserBase {
  password: string
}

export interface UserUpdate {
  full_name?: string
  avatar_url?: string
}

export interface UserResponse extends UserBase {
  id: number
  tier: SubscriptionTier
  is_active: boolean
  is_verified: boolean
  created_at: string
  last_login_at: string | null
}

export interface UserProfile extends UserResponse {
  usage_today: number
  usage_limit: number
  subscription_expires_at: string | null
  api_keys_count: number
}

export interface Token {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
}

export interface TokenPayload {
  sub: number
  exp: number
  iat: number
  type: 'access' | 'refresh'
  jti: string
}

export interface LoginRequest {
  email: string
  password: string
  remember_me?: boolean
}

export interface RegisterRequest extends UserCreate {}

export interface PasswordResetRequest {
  email: string
}

export interface PasswordResetConfirm {
  token: string
  new_password: string
}

export interface EmailVerificationRequest {
  token: string
}

export interface APIKeyCreate {
  name: string
  scopes: string[]
  expires_in_days?: number
}

export interface APIKeyResponse {
  id: number
  name: string
  key_prefix: string
  scopes: string[]
  expires_at: string | null
  last_used_at: string | null
  created_at: string
  revoked_at: string | null
}

export interface APIKeyCreated extends APIKeyResponse {
  key: string
}

export interface SubscriptionInfo {
  tier: SubscriptionTier
  stripe_customer_id: string | null
  stripe_subscription_id: string | null
  expires_at: string | null
  cancel_at_period_end: boolean
}