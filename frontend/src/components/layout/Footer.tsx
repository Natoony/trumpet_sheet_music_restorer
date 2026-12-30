import { Link } from 'react-router-dom'
import { Music, Github, Twitter, Mail, Heart } from 'lucide-react'

export function Footer() {
  const currentYear = new Date().getFullYear()

  const footerLinks = {
    Product: [
      { label: 'Features', href: '#features' },
      { label: 'Pricing', href: '/pricing' },
      { label: 'API Docs', href: '/docs' },
      { label: 'Changelog', href: '/changelog' },
    ],
    Company: [
      { label: 'About', href: '/about' },
      { label: 'Blog', href: '/blog' },
      { label: 'Careers', href: '/careers' },
      { label: 'Contact', href: '/contact' },
    ],
    Resources: [
      { label: 'Documentation', href: '/docs' },
      { label: 'Help Center', href: '/help' },
      { label: 'Community', href: '/community' },
      { label: 'Status', href: '/status' },
    ],
    Legal: [
      { label: 'Privacy', href: '/privacy' },
      { label: 'Terms', href: '/terms' },
      { label: 'Security', href: '/security' },
      { label: 'Cookies', href: '/cookies' },
    ],
  }

  const socialLinks = [
    { icon: Github, href: 'https://github.com', label: 'GitHub' },
    { icon: Twitter, href: 'https://twitter.com', label: 'Twitter' },
    { icon: Mail, href: 'mailto:hello@trumpetrestorer.com', label: 'Email' },
  ]

  return (
    <footer className="bg-ink text-paper-2 border-t border-line/20" role="contentinfo">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-12 lg:py-16">
        <div className="xl:grid xl:grid-cols-5 xl:gap-8">
          {/* Brand */}
          <div className="xl:col-span-1">
            <Link to="/" className="flex items-center gap-2 mb-6" aria-label="Trumpet Sheet Music Restorer Home">
              <Music className="w-10 h-10 text-brass-light" />
              <span className="font-serif text-2xl font-semibold">Trumpet Restorer</span>
            </Link>
            <p className="text-paper-2/70 text-sm leading-relaxed mb-6">
              Transform any musical input into pristine B-flat trumpet sheet music. Built for musicians, by musicians.
            </p>
            <div className="flex gap-4">
              {socialLinks.map((social) => (
                <a
                  key={social.label}
                  href={social.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-paper-2/60 hover:text-brass-light transition-colors"
                  aria-label={social.label}
                >
                  <social.icon className="w-5 h-5" />
                </a>
              ))}
            </div>
          </div>

          {/* Link columns */}
          <div className="grid grid-cols-2 gap-8 mt-10 xl:col-span-4 xl:mt-0">
            {Object.entries(footerLinks).map(([category, links]) => (
              <div key={category}>
                <h4 className="font-semibold text-paper-2 mb-4">{category}</h4>
                <ul className="space-y-3">
                  {links.map((link) => (
                    <li key={link.label}>
                      <Link
                        to={link.href}
                        className="text-paper-2/70 hover:text-brass-light transition-colors text-sm"
                      >
                        {link.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>

        {/* Bottom bar */}
        <div className="mt-12 pt-8 border-t border-line/20">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <p className="text-paper-2/50 text-sm">
              © {currentYear} Trumpet Sheet Music Restorer. All rights reserved.
            </p>
            <p className="text-paper-2/50 text-sm flex items-center gap-1">
              Made with <Heart className="w-4 h-4 text-error-text" aria-hidden="true" /> for trumpet players everywhere
            </p>
          </div>
        </div>
      </div>
    </footer>
  )
}