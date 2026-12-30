import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { Music, User, Key, Shield, CreditCard, Trash2, Plus, Copy, Check, LogOut, Crown, ExternalLink } from 'lucide-react'
import { Header, Footer } from '../components/layout'
import { Button, Input, Card, CardContent, CardHeader, CardTitle, Badge, Progress, Checkbox } from '../components/ui'
import { useAuth } from '../hooks'
import { api, type ApiKeyResponse, type ApiKeyCreated, type UserProfile } from '../lib/api'
import { cn, formatRelativeTime } from '../lib/utils'

const tierLabels: Record<string, string> = {
  free: 'Free',
  pro: 'Pro',
  team: 'Team',
  enterprise: 'Enterprise',
}

const tierFeatures: Record<string, string[]> = {
  free: ['20 restorations/month', 'Watermarked PDFs', 'Basic OCR', 'Community support'],
  pro: ['Unlimited restorations', 'No watermarks', 'MusicXML download', 'Batch processing', 'Priority support', 'API access'],
  team: ['Everything in Pro', 'Shared library', 'Team billing', 'Admin controls', 'SSO integration'],
  enterprise: ['Everything in Team', 'Custom deployment', 'SLA guarantee', 'Dedicated support', 'Custom integrations'],
}

export function SettingsPage() {
  const { user, isAuthenticated, refreshUser, logout } = useAuth()
  const navigate = useNavigate()
  const [activeTab, setActiveTab] = useState<'profile' | 'subscription' | 'api' | 'danger'>('profile')
  const [saving, setSaving] = useState(false)
  const [profileData, setProfileData] = useState({ full_name: '', avatar_url: '' })
  const [apiKeys, setApiKeys] = useState<ApiKeyResponse[]>([])
  const [loadingKeys, setLoadingKeys] = useState(true)
  const [creatingKey, setCreatingKey] = useState(false)
  const [newKeyName, setNewKeyName] = useState('')
  const [newKeyScopes, setNewKeyScopes] = useState(['read', 'write'])
  const [newKeyExpiry, setNewKeyExpiry] = useState('')
  const [showNewKey, setShowNewKey] = useState<ApiKeyCreated | null>(null)

  useEffect(() => {
    if (user) {
      setProfileData({ full_name: user.full_name || '', avatar_url: user.avatar_url || '' })
      fetchApiKeys()
    }
  }, [user])

  const fetchApiKeys = async () => {
    try {
      setLoadingKeys(true)
      const keys = await api.listApiKeys()
      setApiKeys(keys)
    } catch (e) {
      console.error('Failed to fetch API keys:', e)
    } finally {
      setLoadingKeys(false)
    }
  }

  const handleSaveProfile = async () => {
    setSaving(true)
    try {
      await api.updateProfile(profileData)
      await refreshUser()
      alert('Profile updated successfully')
    } catch (e) {
      alert('Failed to update profile')
    } finally {
      setSaving(false)
    }
  }

  const handleCreateApiKey = async () => {
    if (!newKeyName.trim()) return
    setCreatingKey(true)
    try {
      const key = await api.createApiKey({
        name: newKeyName,
        scopes: newKeyScopes,
        expires_in_days: newKeyExpiry ? parseInt(newKeyExpiry) : undefined,
      })
      setShowNewKey(key)
      setNewKeyName('')
      setNewKeyScopes(['read', 'write'])
      setNewKeyExpiry('')
      fetchApiKeys()
    } catch (e) {
      alert('Failed to create API key')
    } finally {
      setCreatingKey(false)
    }
  }

  const handleRevokeKey = async (keyId: number) => {
    if (!confirm('Revoke this API key? This cannot be undone.')) return
    try {
      await api.revokeApiKey(keyId)
      fetchApiKeys()
    } catch (e) {
      alert('Failed to revoke API key')
    }
  }

  const handleCopyKey = (key: string) => {
    navigator.clipboard.writeText(key)
    alert('API key copied to clipboard!')
  }

  if (!isAuthenticated) {
    navigate('/login')
    return null
  }

  const tabs = [
    { id: 'profile', label: 'Profile', icon: User },
    { id: 'subscription', label: 'Subscription', icon: CreditCard },
    { id: 'api', label: 'API Keys', icon: Key },
    { id: 'danger', label: 'Danger Zone', icon: Shield },
  ]

  return (
    <div className="min-h-screen flex flex-col bg-paper">
      <Header />

      <main className="flex-1">
        <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8 py-8">
          {/* Header */}
          <div className="mb-8 animate-fade-in">
            <h1 className="text-h2 font-semibold text-ink">Settings</h1>
            <p className="text-ink-muted mt-1">Manage your account, subscription, and API access</p>
          </div>

          {/* Tabs */}
          <div className="tabs-list mb-8 animate-slide-up">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                role="tab"
                aria-selected={activeTab === tab.id}
                onClick={() => setActiveTab(tab.id as typeof activeTab)}
                className={cn('tab-trigger', activeTab === tab.id && 'data-[state=active]')}
              >
                <tab.icon className="w-4 h-4" />
                {tab.label}
              </button>
            ))}
          </div>

          {/* Tab Content */}
          <Card>
            <CardContent className="p-6">
              {activeTab === 'profile' && (
                <ProfileTab
                  user={user!}
                  profileData={profileData}
                  setProfileData={setProfileData}
                  saving={saving}
                  onSave={handleSaveProfile}
                />
              )}

              {activeTab === 'subscription' && (
                <SubscriptionTab user={user!} navigate={navigate} />
              )}

              {activeTab === 'api' && (
                <ApiKeysTab
                  apiKeys={apiKeys}
                  loadingKeys={loadingKeys}
                  creatingKey={creatingKey}
                  newKeyName={newKeyName}
                  setNewKeyName={setNewKeyName}
                  newKeyScopes={newKeyScopes}
                  setNewKeyScopes={setNewKeyScopes}
                  newKeyExpiry={newKeyExpiry}
                  setNewKeyExpiry={setNewKeyExpiry}
                  showNewKey={showNewKey}
                  setShowNewKey={setShowNewKey}
                  onCreateKey={handleCreateApiKey}
                  onRevokeKey={handleRevokeKey}
                  onCopyKey={handleCopyKey}
                />
              )}

              {activeTab === 'danger' && (
                <DangerTab onLogout={logout} />
              )}
            </CardContent>
          </Card>

          {/* New Key Modal */}
          {showNewKey && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/60 backdrop-blur-sm animate-fade-in">
              <Card className="w-full max-w-xl animate-scale-in">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-brass">
                    <Check className="w-5 h-5" />
                    API Key Created
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="bg-ink/95 text-paper-2 p-4 rounded-xl font-mono text-sm break-all">
                    {showNewKey.key}
                  </div>
                  <p className="text-sm text-ink-muted">
                    <strong>Save this key now.</strong> It will not be shown again.
                  </p>
                  <div className="flex gap-2">
                    <Button
                      variant="primary"
                      className="flex-1"
                      onClick={() => {
                        handleCopyKey(showNewKey.key)
                        setShowNewKey(null)
                      }}
                    >
                      <Copy className="w-4 h-4" />
                      Copy & Close
                    </Button>
                    <Button variant="secondary" onClick={() => setShowNewKey(null)}>
                      I've Saved It
                    </Button>
                  </div>
                </CardContent>
              </Card>
            </div>
          )}
        </div>
      </main>

      <Footer />
    </div>
  )
}

function ProfileTab({ user, profileData, setProfileData, saving, onSave }: {
  user: UserProfile
  profileData: { full_name: string; avatar_url: string }
  setProfileData: React.Dispatch<React.SetStateAction<{ full_name: string; avatar_url: string }>>
  saving: boolean
  onSave: () => void
}) {
  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h3 className="font-serif text-lg font-semibold text-ink mb-4">Profile Information</h3>
        <div className="grid sm:grid-cols-2 gap-4">
          <Input
            label="Full Name"
            value={profileData.full_name}
            onChange={(e) => setProfileData((prev) => ({ ...prev, full_name: e.target.value }))}
            placeholder="Your name"
          />
          <Input
            label="Avatar URL (optional)"
            value={profileData.avatar_url}
            onChange={(e) => setProfileData((prev) => ({ ...prev, avatar_url: e.target.value }))}
            placeholder="https://example.com/avatar.png"
          />
        </div>
        <div className="flex justify-end mt-4">
          <Button onClick={onSave} disabled={saving}>
            {saving ? 'Saving...' : 'Save Changes'}
          </Button>
        </div>
      </div>

      <div className="border-t border-line pt-6">
        <h3 className="font-serif text-lg font-semibold text-ink mb-4">Account Details</h3>
        <dl className="grid sm:grid-cols-2 gap-4 text-sm">
          <div>
            <dt className="text-ink-muted">Email</dt>
            <dd className="font-medium text-ink">{user.email}</dd>
          </div>
          <div>
            <dt className="text-ink-muted">Member Since</dt>
            <dd className="font-medium text-ink">{formatRelativeTime(user.created_at)}</dd>
          </div>
          <div>
            <dt className="text-ink-muted">Last Login</dt>
            <dd className="font-medium text-ink">{user.last_login_at ? formatRelativeTime(user.last_login_at) : 'Never'}</dd>
          </div>
          <div>
            <dt className="text-ink-muted">Status</dt>
            <dd className="font-medium text-ink">{user.is_verified ? 'Verified' : 'Unverified'}</dd>
          </div>
        </dl>
      </div>
    </div>
  )
}

function SubscriptionTab({ user, navigate }: {
  user: UserProfile
  navigate: ReturnType<typeof useNavigate>
}) {
  // Use tier config from outer scope (defined at top of file)
  return (
    <div className="space-y-8 animate-fade-in">
      <div>
        <h3 className="font-serif text-lg font-semibold text-ink mb-4">Current Plan</h3>
        <Card className={cn('relative overflow-hidden', user.tier !== 'free' && 'border-brass/50')}>
          <CardContent className="p-6">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div>
                <div className="flex items-center gap-3">
                  <span className={cn(
                    'px-3 py-1 rounded-full text-sm font-semibold',
                    user.tier === 'free' && 'bg-line text-ink-soft',
                    user.tier === 'pro' && 'bg-brass/10 text-brass',
                    user.tier === 'team' && 'bg-blue-100 text-blue-700',
                    user.tier === 'enterprise' && 'bg-purple-100 text-purple-700'
                  )}>
                    {tierLabels[user.tier]}
                  </span>
                  {user.tier !== 'free' && (
                    <Badge variant="success" size="sm">Active</Badge>
                  )}
                </div>
                <p className="text-ink-muted mt-2">
                  {user.tier === 'free'
                    ? 'Upgrade for unlimited restorations and advanced features'
                    : 'Enjoying full access to all features'}
                </p>
              </div>
              {user.tier === 'free' && (
                <Button variant="primary" onClick={() => navigate('/pricing')}>
                  Upgrade to Pro
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      <div>
        <h3 className="font-serif text-lg font-semibold text-ink mb-4">Feature Comparison</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line">
                <th className="text-left py-3 px-4 font-semibold text-ink">Feature</th>
                {Object.keys(tierLabels).map((tier) => (
                  <th key={tier} className="text-center py-3 px-4 font-semibold text-ink">
                    {tierLabels[tier]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[
                'Monthly Restorations',
                'Watermark-free PDF',
                'MusicXML Download',
                'Batch Processing',
                'API Access',
                'Priority Support',
                'Team Collaboration',
                'SSO Integration',
              ].map((feature) => (
                <tr key={feature} className="border-b border-line/50">
                  <td className="py-3 px-4 font-medium text-ink">{feature}</td>
                  {Object.entries(tierFeatures).map(([tier, features]) => (
                    <td key={tier} className="text-center py-3 px-4">
                      {features.some((f) => f.toLowerCase().includes(feature.toLowerCase().split(' ')[0])) ? (
                        <Check className="w-5 h-5 text-green-600 mx-auto" />
                      ) : (
                        <span className="w-5 h-5 mx-auto text-line">✕</span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {user.tier === 'free' && (
        <Card className="bg-brass/5 border-brass/20">
          <CardContent className="p-6 text-center">
            <h4 className="font-serif text-lg font-semibold text-ink mb-2">Ready for Unlimited Restorations?</h4>
            <p className="text-ink-muted mb-4">Upgrade to Pro for $12/month and unlock all features.</p>
            <Button variant="primary" onClick={() => navigate('/pricing')}>
              View Pricing Plans
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  )
}

function ApiKeysTab({
  apiKeys,
  loadingKeys,
  creatingKey,
  newKeyName,
  setNewKeyName,
  newKeyScopes,
  setNewKeyScopes,
  newKeyExpiry,
  setNewKeyExpiry,
  showNewKey,
  setShowNewKey,
  onCreateKey,
  onRevokeKey,
  onCopyKey,
}: {
  apiKeys: ApiKeyResponse[]
  loadingKeys: boolean
  creatingKey: boolean
  newKeyName: string
  setNewKeyName: (v: string) => void
  newKeyScopes: string[]
  setNewKeyScopes: (v: string[]) => void
  newKeyExpiry: string
  setNewKeyExpiry: (v: string) => void
  showNewKey: ApiKeyCreated | null
  setShowNewKey: (v: ApiKeyCreated | null) => void
  onCreateKey: () => void
  onRevokeKey: (id: number) => void
  onCopyKey: (key: string) => void
}) {
  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <h3 className="font-serif text-lg font-semibold text-ink">API Keys</h3>
        <Button variant="secondary" onClick={() => setShowNewKey({} as ApiKeyCreated)}> {/* Trigger modal via state */}
          <Plus className="w-4 h-4" />
          <span>Create API Key</span>
        </Button>
      </div>

      {/* Create Key Form (inline) */}
      <Card className="bg-sage/30 border-sage">
        <CardHeader>
          <CardTitle>Create New API Key</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <Input
            label="Key Name"
            value={newKeyName}
            onChange={(e) => setNewKeyName(e.target.value)}
            placeholder="e.g., Mobile App, CI/CD Pipeline"
          />
          <div>
            <label className="form-label">Scopes</label>
            <div className="flex gap-4">
              {['read', 'write', 'admin'].map((scope) => (
                <Checkbox
                  key={scope}
                  label={scope.charAt(0).toUpperCase() + scope.slice(1)}
                  checked={newKeyScopes.includes(scope)}
                  onCheckedChange={(checked) => setNewKeyScopes(
                    checked ? [...newKeyScopes, scope] : newKeyScopes.filter((s) => s !== scope)
                  )}
                />
              ))}
            </div>
          </div>
          <Input
            label="Expires In (days, optional)"
            type="number"
            min={1}
            max={365}
            value={newKeyExpiry}
            onChange={(e) => setNewKeyExpiry(e.target.value)}
            placeholder="Leave empty for no expiry"
          />
          <Button onClick={onCreateKey} disabled={creatingKey || !newKeyName.trim()}>
            {creatingKey ? 'Creating...' : 'Create API Key'}
          </Button>
        </CardContent>
      </Card>

      {/* Existing Keys */}
      {loadingKeys ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Card key={i} className="animate-pulse">
              <CardContent className="p-4">
                <div className="h-5 w-48 skeleton" />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : apiKeys.length === 0 ? (
        <Card>
          <CardContent className="p-8 text-center">
            <Key className="w-12 h-12 text-line mx-auto mb-4" />
            <h4 className="font-serif font-semibold text-ink mb-2">No API Keys Yet</h4>
            <p className="text-ink-muted mb-4">Create your first API key above to access the REST API.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {apiKeys.map((key) => (
            <Card key={key.id}>
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="flex items-center gap-3">
                      <span className="font-medium text-ink">{key.name}</span>
                      <Badge variant="info">{key.key_prefix}...</Badge>
                      {key.revoked_at && <Badge variant="warning">Revoked</Badge>}
                    </div>
                    <div className="flex items-center gap-4 mt-2 text-sm text-ink-muted">
                      <span>Scopes: {key.scopes.join(', ')}</span>
                      <span>Created: {formatRelativeTime(key.created_at)}</span>
                      {key.expires_at && <span>Expires: {formatRelativeTime(key.expires_at)}</span>}
                      {key.last_used_at && <span>Last used: {formatRelativeTime(key.last_used_at)}</span>}
                    </div>
                  </div>
                  {!key.revoked_at && (
                    <Button variant="ghost" size="sm" onClick={() => onRevokeKey(key.id)} className="text-error-text hover:bg-error/20">
                      <Trash2 className="w-4 h-4" />
                      Revoke
                    </Button>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

function DangerTab({ onLogout }: { onLogout: () => void }) {
  return (
    <div className="space-y-8 animate-fade-in">
      <div>
        <h3 className="font-serif text-lg font-semibold text-error-text mb-4 flex items-center gap-2">
          <Shield className="w-5 h-5" />
          Danger Zone
        </h3>
        <p className="text-ink-muted">
          These actions are irreversible. Please be certain before proceeding.
        </p>
      </div>

      <Card className="border-error-border bg-error/30">
        <CardContent className="p-6">
          <div className="flex items-center justify-between">
            <div>
              <h4 className="font-semibold text-error-text">Delete Account</h4>
              <p className="text-ink-muted mt-1">
                Permanently delete your account and all associated data including restored scores,
                API keys, and subscription. This action cannot be undone.
              </p>
            </div>
            <Button variant="danger" onClick={onLogout}>
              <Trash2 className="w-4 h-4" />
              Delete Account
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card className="border-warning-border bg-warning/30">
        <CardContent className="p-6">
          <div className="flex items-center justify-between">
            <div>
              <h4 className="font-semibold text-warning-text">Sign Out Everywhere</h4>
              <p className="text-ink-muted mt-1">
                Revoke all active sessions and API tokens. You'll need to sign in again on all devices.
              </p>
            </div>
            <Button variant="secondary" onClick={onLogout}>
              <LogOut className="w-4 h-4" />
              Sign Out Everywhere
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}