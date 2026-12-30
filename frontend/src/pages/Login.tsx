import { useState } from 'react'
import { Link, useNavigate, useLocation } from 'react-router-dom'
import { Music, Eye, EyeOff, Loader2, AlertCircle } from 'lucide-react'
import { Header, Footer } from '../components/layout'
import { Button, Input, Checkbox, Card } from '../components/ui'
import { useAuth } from '../hooks'
import { cn } from '../lib/utils'

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const { login, isLoading } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [rememberMe, setRememberMe] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')

  const from = (location.state as { from?: string })?.from || '/'

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')

    try {
      await login(email, password, rememberMe)
      navigate(from, { replace: true })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Login failed. Please try again.')
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-paper">
      <Header />

      <main className="flex-1 flex items-center justify-center py-12 px-4">
        <Card className="w-full max-w-md animate-scale-in">
          <CardHeader className="text-center">
            <div className="mx-auto mb-4">
              <Music className="w-12 h-12 text-brass mx-auto" />
            </div>
            <CardTitle>Welcome Back</CardTitle>
            <p className="text-ink-muted text-sm mt-2">Sign in to access your restored scores</p>
          </CardHeader>
          <CardContent>
            {error && (
              <div className="mb-4 p-3 bg-error border border-error-border rounded-lg text-error-text text-sm flex items-center gap-2 animate-slide-down">
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <Input
                label="Email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
                autoComplete="email"
                autoFocus
              />

              <div className="relative">
                <Input
                  label="Password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  required
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-[38px] text-ink-muted hover:text-ink transition-colors"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                </button>
              </div>

              <Checkbox
                label="Remember me for 30 days"
                checked={rememberMe}
                onCheckedChange={setRememberMe}
              />

              <Button type="submit" className="w-full" disabled={isLoading} size="lg">
                {isLoading ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin" />
                    Signing in...
                  </>
                ) : (
                  'Sign In'
                )}
              </Button>
            </form>

            <div className="mt-6 text-center text-sm text-ink-muted">
              <p>Don't have an account? <Link to="/register" className="text-brass hover:underline font-medium">Create one</Link></p>
              <p className="mt-2"><Link to="/forgot-password" className="text-brass hover:underline">Forgot password?</Link></p>
            </div>
          </CardContent>
        </Card>
      </main>

      <Footer />
    </div>
  )
}