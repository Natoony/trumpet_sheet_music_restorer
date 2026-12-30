import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Music, Eye, EyeOff, Loader2, AlertCircle, CheckCircle } from 'lucide-react'
import { Header, Footer } from '../components/layout'
import { Button, Input, Checkbox, Card, CardContent, CardHeader, CardTitle } from '../components/ui'
import { useAuth } from '../hooks'
import { cn } from '../lib/utils'

export function RegisterPage() {
  const navigate = useNavigate()
  const { register, isLoading } = useAuth()
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    confirmPassword: '',
    fullName: '',
  })
  const [showPassword, setShowPassword] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const validate = () => {
    const newErrors: Record<string, string> = {}

    if (!formData.email) {
      newErrors.email = 'Email is required'
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email)) {
      newErrors.email = 'Please enter a valid email address'
    }

    if (!formData.password) {
      newErrors.password = 'Password is required'
    } else if (formData.password.length < 8) {
      newErrors.password = 'Password must be at least 8 characters'
    } else if (!/[A-Z]/.test(formData.password)) {
      newErrors.password = 'Password must contain at least one uppercase letter'
    } else if (!/[a-z]/.test(formData.password)) {
      newErrors.password = 'Password must contain at least one lowercase letter'
    } else if (!/\d/.test(formData.password)) {
      newErrors.password = 'Password must contain at least one number'
    } else if (!/[!@#$%^&*(),.?":{}|<>]/.test(formData.password)) {
      newErrors.password = 'Password must contain at least one special character'
    }

    if (formData.password !== formData.confirmPassword) {
      newErrors.confirmPassword = 'Passwords do not match'
    }

    setErrors(newErrors)
    return Object.keys(newErrors).length === 0
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!validate()) return

    try {
      await register(formData.email, formData.password, formData.fullName)
      navigate('/')
    } catch (e) {
      setErrors({ form: e instanceof Error ? e.message : 'Registration failed. Please try again.' })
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
            <CardTitle>Create Your Account</CardTitle>
            <p className="text-ink-muted text-sm mt-2">Start restoring sheet music in seconds</p>
          </CardHeader>
          <CardContent>
            {errors.form && (
              <div className="mb-4 p-3 bg-error border border-error-border rounded-lg text-error-text text-sm flex items-center gap-2 animate-slide-down">
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
                {errors.form}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <Input
                label="Full Name (optional)"
                type="text"
                value={formData.fullName}
                onChange={(e) => {
                  setFormData((prev) => ({ ...prev, fullName: e.target.value }))
                  if (errors.fullName) setErrors((prev) => ({ ...prev, fullName: '' }))
                }}
                placeholder="John Trumpet"
                error={errors.fullName}
              />

              <Input
                label="Email"
                type="email"
                value={formData.email}
                onChange={(e) => {
                  setFormData((prev) => ({ ...prev, email: e.target.value }))
                  if (errors.email) setErrors((prev) => ({ ...prev, email: '' }))
                }}
                placeholder="you@example.com"
                required
                autoComplete="email"
                autoFocus
                error={errors.email}
              />

              <div className="relative">
                <Input
                  label="Password"
                  type={showPassword ? 'text' : 'password'}
                  value={formData.password}
                  onChange={(e) => {
                    setFormData((prev) => ({ ...prev, password: e.target.value }))
                    if (errors.password) setErrors((prev) => ({ ...prev, password: '' }))
                  }}
                  placeholder="••••••••"
                  required
                  autoComplete="new-password"
                  error={errors.password}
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

              <div className="relative">
                <Input
                  label="Confirm Password"
                  type={showPassword ? 'text' : 'password'}
                  value={formData.confirmPassword}
                  onChange={(e) => {
                    setFormData((prev) => ({ ...prev, confirmPassword: e.target.value }))
                    if (errors.confirmPassword) setErrors((prev) => ({ ...prev, confirmPassword: '' }))
                  }}
                  placeholder="••••••••"
                  required
                  autoComplete="new-password"
                  error={errors.confirmPassword}
                />
              </div>

              {/* Password Requirements */}
              <Card variant="glass" padding="default">
                <p className="font-medium text-ink mb-3">Password must contain:</p>
                <ul className="space-y-2">
                  <li className={cn('flex items-center gap-2 text-sm', formData.password.length >= 8 ? 'text-green-600' : 'text-ink-muted')}>
                    <CheckCircle className="w-4 h-4 flex-shrink-0" /> At least 8 characters
                  </li>
                  <li className={cn('flex items-center gap-2 text-sm', /[A-Z]/.test(formData.password) ? 'text-green-600' : 'text-ink-muted')}>
                    <CheckCircle className="w-4 h-4 flex-shrink-0" /> One uppercase letter
                  </li>
                  <li className={cn('flex items-center gap-2 text-sm', /[a-z]/.test(formData.password) ? 'text-green-600' : 'text-ink-muted')}>
                    <CheckCircle className="w-4 h-4 flex-shrink-0" /> One lowercase letter
                  </li>
                  <li className={cn('flex items-center gap-2 text-sm', /\d/.test(formData.password) ? 'text-green-600' : 'text-ink-muted')}>
                    <CheckCircle className="w-4 h-4 flex-shrink-0" /> One number
                  </li>
                  <li className={cn('flex items-center gap-2 text-sm', /[!@#$%^&*(),.?":{}|<>]/.test(formData.password) ? 'text-green-600' : 'text-ink-muted')}>
                    <CheckCircle className="w-4 h-4 flex-shrink-0" /> One special character
                  </li>
                </ul>
              </Card>

              <Checkbox
                label="I agree to the Terms of Service and Privacy Policy"
                checked={true} // Required for registration
                onCheckedChange={() => {}} // Always true
              />

              <Button type="submit" className="w-full" disabled={isLoading} size="lg">
                {isLoading ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin" />
                    Creating account...
                  </>
                ) : (
                  'Create Account'
                )}
              </Button>
            </form>

            <div className="mt-6 text-center text-sm text-ink-muted">
              <p>Already have an account? <Link to="/login" className="text-brass hover:underline font-medium">Sign in</Link></p>
            </div>
          </CardContent>
        </Card>
      </main>

      <Footer />
    </div>
  )
}