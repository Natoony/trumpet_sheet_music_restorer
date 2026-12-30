import { useState } from 'react'
import { Check, Download, Share2, Link } from 'lucide-react'
import { cn } from '../../lib/utils'
import { Button } from '../ui'

interface ShareCardProps {
  jobId: string
  title: string
  pdfUrl: string
  xmlUrl: string
  thumbnailUrl?: string
  className?: string
}

export function ShareCard({ jobId, title, pdfUrl, xmlUrl, thumbnailUrl, className }: ShareCardProps) {
  const [copied, setCopied] = useState<string | null>(null)
  const shareUrl = `${window.location.origin}/result/${jobId}`

  const copyToClipboard = async (text: string, label: string) => {
    await navigator.clipboard.writeText(text)
    setCopied(label)
    setTimeout(() => setCopied(null), 2000)
  }

  const handleShare = async () => {
    if (navigator.share) {
      try {
        await navigator.share({
          title: `Trumpet Sheet Music: ${title}`,
          text: `Check out this restored trumpet part: ${title}`,
          url: shareUrl,
        })
      } catch (e) {
        if ((e as Error).name !== 'AbortError') {
          await copyToClipboard(shareUrl, 'Link')
        }
      }
    } else {
      await copyToClipboard(shareUrl, 'Link')
    }
  }

  return (
    <div className={cn('card p-5 space-y-4', className)}>
      <div className="flex items-start gap-3">
        {thumbnailUrl && (
          <img
            src={thumbnailUrl}
            alt={title}
            className="w-20 h-20 rounded-lg object-cover border border-line flex-shrink-0"
          />
        )}
        <div className="flex-1 min-w-0">
          <h3 className="font-serif text-lg font-semibold text-ink truncate">{title}</h3>
          <p className="text-sm text-ink-soft mt-1">Restored B♭ Trumpet Part</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button
          variant="primary"
          size="sm"
          onClick={() => window.open(pdfUrl, '_blank')}
        >
          <Download className="w-4 h-4" />
          <span>PDF</span>
        </Button>

        <Button
          variant="secondary"
          size="sm"
          onClick={() => window.open(xmlUrl, '_blank')}
        >
          <Download className="w-4 h-4" />
          <span>MusicXML</span>
        </Button>

        <Button
          variant="ghost"
          size="sm"
          onClick={handleShare}
        >
          {copied === 'Link' ? <Check className="w-4 h-4 text-green-600" /> : <Share2 className="w-4 h-4" />}
          <span>{copied === 'Link' ? 'Copied!' : 'Share'}</span>
        </Button>

        <Button
          variant="ghost"
          size="sm"
          onClick={() => copyToClipboard(shareUrl, 'Link')}
        >
          {copied === 'Link' ? <Check className="w-4 h-4 text-green-600" /> : <Link className="w-4 h-4" />}
          <span className="hidden sm:inline">{copied === 'Link' ? 'Copied!' : 'Copy Link'}</span>
        </Button>
      </div>

      <div className="pt-3 border-t border-line">
        <p className="text-xs text-ink-soft font-mono break-all">{shareUrl}</p>
      </div>
    </div>
  )
}