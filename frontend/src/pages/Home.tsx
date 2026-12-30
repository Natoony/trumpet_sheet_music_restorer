import { Link } from 'react-router-dom'
import { Music, Upload, Mic, Camera, Zap, Shield, Clock, ArrowRight, CheckCircle, Sparkles, BarChart3, Users, Globe } from 'lucide-react'
import { Header, Footer } from '../components/layout'
import { Button, Badge, Card } from '../components/ui'

const features = [
  {
    icon: Upload,
    title: 'Scan & Restore',
    description: 'Upload photos, scans, or PDFs of damaged sheet music. Our OpenCV pipeline fixes perspective, tears, blur, and skew before recognition.',
    metric: '400 DPI',
  },
  {
    icon: Mic,
    title: 'Record & Transcribe',
    description: 'Play or hum a melody into your microphone. CREPE pitch detection + rhythm quantization creates accurate notation instantly.',
    metric: '~15ms/frame',
  },
  {
    icon: Camera,
    title: 'Camera Capture',
    description: 'Take a photo directly in the app. Auto-flash, grid overlay, and multi-page support for complete scores.',
    metric: 'Multi-page',
  },
  {
    icon: Zap,
    title: 'Trumpet-Specialized',
    description: 'B♭ transposition, range validation (F#3–G6), cutoff measure healing, idiomatic beaming — built for trumpet players.',
    metric: 'F#3–G6',
  },
  {
    icon: Shield,
    title: 'MuseScore Engraving',
    description: 'Vector PDF output via MuseScore 4 — not bitmaps. Edit the MusicXML in MuseScore for perfect results.',
    metric: 'Vector PDF',
  },
  {
    icon: Clock,
    title: 'Fast & Private',
    description: 'Process in seconds. Your files are encrypted, auto-deleted after 24h, and never used for training without consent.',
    metric: '<30s avg',
  },
]

const stats = [
  { value: '10K+', label: 'Scores Restored' },
  { value: '4.9★', label: 'User Rating' },
  { value: '<30s', label: 'Avg Processing' },
  { value: 'SOC2', label: 'Certified', href: '/security' },
]

const integrations = [
  { name: 'MuseScore', icon: Music },
  { name: 'MusicXML', icon: BarChart3 },
  { name: 'PDF', icon: Globe },
  { name: 'API', icon: Users },
]

export function HomePage() {
  return (
    <div className="min-h-screen flex flex-col">
      <Header />

      <main className="flex-1">
        {/* Hero Section */}
        <section className="relative overflow-hidden" aria-labelledby="hero-title">
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_80%_50%_at_50%_-20%,rgba(154,100,24,0.04),transparent)]" />
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_60%_40%_at_100%_100%,rgba(228,236,227,0.5),transparent)]" />

          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-16 lg:py-24 relative">
            <div className="grid lg:grid-cols-[1.2fr_0.8fr] gap-12 lg:gap-16 items-center">
              {/* Hero Content */}
              <div className="text-center lg:text-left">
                <Badge variant="brass" className="mb-6 animate-fade-in" size="lg">
                  <Sparkles className="w-4 h-4" />
                  Now with Audio Transcription — Record, hum, or play to get notation
                </Badge>

                <h1 id="hero-title" className="text-display text-ink mb-6 text-balance animate-slide-up stagger-1">
                  Turn Any Musical Input Into{' '}
                  <span className="text-brass">Pristine B♭ Trumpet Parts</span>
                </h1>

                <p className="text-body-lg text-ink-muted max-w-2xl lg:mx-0 mx-auto mb-10 animate-slide-up stagger-2">
                  Upload a torn scan, record a melody, or snap a photo — get a professionally engraved,
                  printable PDF and editable MusicXML in seconds. No software to install.
                </p>

                <div className="flex flex-col sm:flex-row items-center justify-center lg:justify-start gap-4 animate-slide-up stagger-3">
                  <Link to="/upload">
                    <Button size="xl" variant="primary" className="w-full sm:w-auto gap-3">
                      <Music className="w-6 h-6" />
                      Start Restoring Free
                      <ArrowRight className="w-5 h-5" />
                    </Button>
                  </Link>
                  <Link to="/demo">
                    <Button size="xl" variant="secondary" className="w-full sm:w-auto gap-3">
                      View Demo Output
                      <ArrowRight className="w-5 h-5" />
                    </Button>
                  </Link>
                </div>

                <div className="mt-8 flex flex-wrap items-center justify-center lg:justify-start gap-6 text-sm text-ink-muted animate-fade-in stagger-4">
                  <div className="flex items-center gap-2">
                    <CheckCircle className="w-4 h-4 text-success-text" />
                    Free tier: 20 restorations/month
                  </div>
                  <div className="flex items-center gap-2">
                    <CheckCircle className="w-4 h-4 text-success-text" />
                    No credit card required
                  </div>
                  <div className="flex items-center gap-2">
                    <CheckCircle className="w-4 h-4 text-success-text" />
                    Cancel anytime
                  </div>
                </div>
              </div>

              {/* Hero Visual */}
              <div className="relative animate-scale-in stagger-3">
                <div className="aspect-square max-w-md mx-auto lg:mx-0 relative">
                  <div className="absolute inset-0 rounded-3xl bg-gradient-to-br from-brass/10 via-transparent to-sage/10" />
                  <div className="absolute inset-0 rounded-3xl border border-line/30" />
                  <div className="relative rounded-3xl overflow-hidden bg-ink/95 p-8 flex items-center justify-center min-h-[320px]">
                    <div className="text-center text-paper-2/60">
                      <Music className="w-28 h-28 mx-auto mb-6 opacity-30" />
                      <p className="text-lg font-medium">Interactive Demo</p>
                      <p className="text-sm mt-1">Drag to compare original vs restored</p>
                    </div>
                  </div>

                  {/* Floating stat badges */}
                  <div className="absolute -top-4 -right-4 lg:-right-8 animate-slide-in-right">
                    <Card variant="elevated" className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <div className="w-10 h-10 rounded-xl bg-brass/10 flex items-center justify-center">
                          <Music className="w-5 h-5 text-brass" />
                        </div>
                        <div>
                          <p className="font-semibold text-ink">4.9★</p>
                          <p className="text-xs text-ink-muted">User Rating</p>
                        </div>
                      </div>
                    </Card>
                  </div>

                  <div className="absolute -bottom-4 -left-4 lg:-left-8 animate-slide-in-right" style={{ animationDelay: '0.3s' }}>
                    <Card variant="elevated" className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <div className="w-10 h-10 rounded-xl bg-success/10 flex items-center justify-center">
                          <CheckCircle className="w-5 h-5 text-success-text" />
                        </div>
                        <div>
                          <p className="font-semibold text-ink">&lt;30s</p>
                          <p className="text-xs text-ink-muted">Avg Processing</p>
                        </div>
                      </div>
                    </Card>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Stats Bar */}
        <section className="py-10 border-y border-line bg-paper-2/50">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-8">
              {stats.map((stat, index) => (
                <div key={stat.label} className="text-center animate-fade-in" style={{ animationDelay: `${index * 100}ms` }}>
                  {stat.href ? (
                    <Link to={stat.href} className="group">
                      <div className="font-serif text-3xl lg:text-4xl font-semibold text-ink mb-1">{stat.value}</div>
                      <div className="text-ink-muted text-sm group-hover:text-brass transition-colors">{stat.label}</div>
                    </Link>
                  ) : (
                    <div className="text-center animate-fade-in" style={{ animationDelay: `${index * 100}ms` }}>
                      <div className="font-serif text-3xl lg:text-4xl font-semibold text-ink mb-1">{stat.value}</div>
                      <div className="text-ink-muted text-sm">{stat.label}</div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Features */}
        <section className="py-20 lg:py-28" aria-labelledby="features-title">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="text-center max-w-3xl mx-auto mb-16 animate-fade-in">
              <Badge variant="neutral" className="mb-4" size="lg">Features</Badge>
              <h2 id="features-title" className="text-h2 text-ink mb-4">
                Everything You Need for Perfect Parts
              </h2>
              <p className="text-body-lg text-ink-muted">
                From damaged paper to live audio — one tool handles it all with trumpet-specific intelligence.
              </p>
            </div>

            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
              {features.map((feature, index) => (
                <Card
                  key={feature.title}
                  variant="interactive"
                  padding="comfortable"
                  className="animate-slide-up"
                  style={{ animationDelay: `${index * 80}ms` }}
                >
                  <div className="flex items-start gap-4">
                    <div className="flex-shrink-0 w-14 h-14 rounded-2xl bg-sage flex items-center justify-center">
                      <feature.icon className="w-7 h-7 text-[#24382E]" aria-hidden="true" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-4 mb-2">
                        <h3 className="font-serif text-xl font-semibold text-ink">{feature.title}</h3>
                        <Badge variant="brass" size="sm">{feature.metric}</Badge>
                      </div>
                      <p className="text-ink-muted leading-relaxed">{feature.description}</p>
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* How It Works */}
        <section className="py-20 lg:py-28 bg-paper-2/50" aria-labelledby="how-title">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="text-center max-w-3xl mx-auto mb-16 animate-fade-in">
              <Badge variant="neutral" className="mb-4" size="lg">How It Works</Badge>
              <h2 id="how-title" className="text-h2 text-ink mb-4">
                Three Steps to Your Part
              </h2>
              <p className="text-body-lg text-ink-muted">
                Simple workflow, professional results — no music notation expertise required.
              </p>
            </div>

            <div className="relative max-w-4xl mx-auto">
              {/* Connecting line */}
              <div className="hidden lg:block absolute top-14 left-1/2 w-px h-[calc(100%-56px)] bg-gradient-to-b from-transparent via-line to-transparent" />

              <div className="grid md:grid-cols-3 gap-8">
                {[
                  { step: 1, title: 'Upload Your Input', description: 'Drag & drop a scan, PDF, or record audio directly in the browser. Camera capture supported too.', icon: Upload },
                  { step: 2, title: 'AI Restoration & Transcription', description: 'Our pipeline restores images (deskew, de-torn, de-blur) and transcribes audio (CREPE + quantization).', icon: Zap },
                  { step: 3, title: 'Download Professional Output', description: 'Get a vector PDF ready to print and editable MusicXML for MuseScore. Share or save to library.', icon: CheckCircle },
                ].map((item, index) => (
                  <div key={item.step} className="relative text-center animate-slide-up" style={{ animationDelay: `${index * 150}ms` }}>
                    <div className="relative z-10 mx-auto mb-6">
                      <div className="w-28 h-28 rounded-2xl bg-brass text-paper-2 flex items-center justify-center text-3xl font-bold mx-auto mb-4 shadow-brass">
                        {item.step}
                      </div>
                      {index < 2 && (
                        <div className="hidden lg:block absolute top-14 left-[calc(50%+70px)] w-[calc(50%-80px)] h-px bg-gradient-to-r from-line to-transparent" />
                      )}
                    </div>
                    <div className="relative z-10">
                      <div className="w-14 h-14 rounded-2xl bg-sage flex items-center justify-center mx-auto mb-4">
                        <item.icon className="w-7 h-7 text-[#24382E]" aria-hidden="true" />
                      </div>
                      <h3 className="font-serif text-lg font-semibold text-ink mb-2">Step {item.step}</h3>
                      <p className="text-ink-muted">{item.description}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Integrations */}
        <section className="py-16 border-y border-line">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="text-center mb-12 animate-fade-in">
              <Badge variant="neutral" className="mb-4" size="lg">Integrations</Badge>
              <h2 className="text-h2 text-ink mb-4">Works With Your Tools</h2>
              <p className="text-body-lg text-ink-muted">Export to the tools you already use</p>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-8 text-ink-muted/60">
              {integrations.map((item) => (
                <div key={item.name} className="flex items-center gap-2 font-medium hover:text-ink transition-colors">
                  <item.icon className="w-5 h-5" />
                  {item.name}
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* CTA */}
        <section className="py-20 lg:py-28" aria-labelledby="cta-title">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <Card variant="elevated" className="relative overflow-hidden p-8 md:p-16 lg:p-20 text-center animate-fade-in">
              <div className="absolute inset-0 bg-gradient-to-br from-brass/5 via-transparent to-sage/5" />
              <div className="absolute inset-0 bg-[url('/grid.svg')] opacity-5" />
              <div className="relative z-10 max-w-2xl mx-auto">
                <Badge variant="brass" className="mb-4" size="lg">Ready to restore your music?</Badge>
                <h2 id="cta-title" className="text-h2 text-ink mb-4">
                  Join thousands of trumpet players who restore their music with confidence.
                </h2>
                <p className="text-body-lg text-ink-muted mb-8">
                  Free forever for occasional use. Upgrade for unlimited restorations and advanced features.
                </p>
                <Link to="/upload">
                  <Button size="xl" variant="primary" className="gap-3">
                    <Music className="w-6 h-6" />
                    Restore Your First Score Free
                    <ArrowRight className="w-5 h-5" />
                  </Button>
                </Link>
              </div>
            </Card>
          </div>
        </section>
      </main>

      <Footer />
    </div>
  )
}