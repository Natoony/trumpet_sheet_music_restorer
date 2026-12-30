import { useEffect, useState } from 'react'
import { Link, useParams, useNavigate } from 'react-router-dom'
import { Music, Download, FileText, RotateCcw, ChevronLeft, ChevronRight, X, CheckCircle, AlertCircle } from 'lucide-react'
import { Header, Footer } from '../components/layout'
import { Button, Badge, Card } from '../components/ui'
import { PDFViewer, ComparisonSlider, ShareCard } from '../components/result'
import { useJobDetail, usePdfDownload, useXmlDownload } from '../hooks'
import { api } from '../lib/api'
import { cn, formatRelativeTime, formatFileSize } from '../lib/utils'
import { useJobStore } from '../store'

export function ResultPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { currentJob, setCurrentJob } = useJobStore()
  const pdfDownload = usePdfDownload(id || '')
  const xmlDownload = useXmlDownload(id || '')

  const { data: job, isLoading, error, refetch } = useJobDetail(id || null)
  const [showComparison, setShowComparison] = useState(false)
  const [originalImage, setOriginalImage] = useState<string | null>(null)

  useEffect(() => {
    if (job) {
      setCurrentJob(job)
      // Load original image for comparison if available
      if (job.original_content_type.startsWith('image/')) {
        api.getJob(id!).then((fullJob) => {
          if (fullJob.original_content_type.startsWith('image/')) {
            // Would need original file URL - for now use placeholder
          }
        })
      }
    }
  }, [job, setCurrentJob, id])

  if (isLoading) {
    return (
      <div className="min-h-screen flex flex-col">
        <Header />
        <main className="flex-1 flex items-center justify-center">
          <div className="text-center">
            <Music className="w-12 h-12 animate-spin text-brass mx-auto mb-4" />
            <p className="text-ink-muted">Loading your restored score...</p>
          </div>
        </main>
        <Footer />
      </div>
    )
  }

  if (error || !job || job.status !== 'completed') {
    return (
      <div className="min-h-screen flex flex-col">
        <Header />
        <main className="flex-1 flex items-center justify-center">
          <div className="text-center p-8">
            <AlertCircle className="w-16 h-16 text-error-text mx-auto mb-4" />
            <h1 className="text-h2 font-semibold text-ink mb-2">Score Not Ready</h1>
            <p className="text-ink-muted mb-6">
              {job?.status === 'failed' ? 'The restoration failed.' : 'The restoration is still in progress.'}
            </p>
            <Link to={`/job/${id}`}>
              <Button variant="primary" size="lg">
                <Music className="w-5 h-5" />
                View Job Status
              </Button>
            </Link>
          </div>
        </main>
        <Footer />
      </div>
    )
  }

  const title = job.options.title || job.original_filename.replace(/\.[^/.]+$/, '').replace(/_/g, ' ')

  return (
    <div className="min-h-screen flex flex-col">
      <Header />

      <main className="flex-1">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8">
          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-8">
            <div>
              <Link to="/library" className="text-ink-muted hover:text-brass text-sm mb-2 inline-block">
                ← Back to Library
              </Link>
              <div className="flex items-center gap-3">
                <h1 className="text-h2 font-semibold text-ink">{title}</h1>
                <Badge variant="success">Completed</Badge>
              </div>
              <p className="text-ink-muted text-sm mt-1">
                Completed {formatRelativeTime(job.completed_at || job.created_at)} • {job.page_count} page(s) • {formatFileSize(job.output_pdf_size || 0)}
              </p>
            </div>
            <div className="flex gap-2">
              <Button variant="primary" onClick={() => pdfDownload.mutate()} disabled={pdfDownload.isPending}>
                <Download className="w-4 h-4" />
                {pdfDownload.isPending ? 'Preparing...' : 'Download PDF'}
              </Button>
              <Button variant="secondary" onClick={() => xmlDownload.mutate()} disabled={xmlDownload.isPending}>
                <FileText className="w-4 h-4" />
                {xmlDownload.isPending ? 'Preparing...' : 'Download MusicXML'}
              </Button>
              <ShareCard
                jobId={job.id}
                title={title}
                pdfUrl={job.output_pdf_url || ''}
                xmlUrl={job.output_xml_url || ''}
              />
            </div>
          </div>

          <div className="grid lg:grid-cols-[1fr_380px] gap-8">
            {/* Main Content */}
            <div className="space-y-6">
              {/* PDF Viewer */}
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle>Restored Score</CardTitle>
                  <div className="flex items-center gap-2">
                    <Button variant="ghost" size="sm" onClick={() => setShowComparison(!showComparison)}>
                      {showComparison ? <X className="w-4 h-4" /> : <RotateCcw className="w-4 h-4" />}
                      {showComparison ? 'Hide Comparison' : 'Compare'}
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="p-0">
                  {showComparison && originalImage && (
                    <div className="p-4 border-b border-line">
                      <ComparisonSlider
                        beforeSrc={originalImage}
                        afterSrc={job.output_pdf_url || ''}
                        beforeLabel="Original"
                        afterLabel="Restored"
                        className="h-[500px]"
                      />
                    </div>
                  )}
                  <PDFViewer
                    url={job.output_pdf_url || ''}
                    fileName={`${title}.pdf`}
                    className="min-h-[600px]"
                  />
                </CardContent>
              </Card>

              {/* Warnings */}
              {job.logs.some((log) => log.includes('[WARNING]')) && (
                <Card className="border-warning-border bg-warning/30">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-warning-text">
                      <AlertCircle className="w-5 h-5" />
                      Review Before Printing
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ul className="space-y-2 text-sm text-warning-text">
                      {job.logs
                        .filter((log) => log.includes('[WARNING]'))
                        .map((log, index) => (
                          <li key={index} className="flex items-start gap-2">
                            <CheckCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                            <span>{log.replace('[WARNING] ', '')}</span>
                          </li>
                        ))}
                    </ul>
                    <p className="mt-3 text-xs text-warning-text/80">
                      Open the MusicXML in MuseScore to correct any issues before printing.
                    </p>
                  </CardContent>
                </Card>
              )}

              {/* Engine Info */}
              <Card>
                <CardHeader>
                  <CardTitle>Processing Details</CardTitle>
                </CardHeader>
                <CardContent>
                  <dl className="grid sm:grid-cols-2 gap-4 text-sm">
                    <div>
                      <dt className="text-ink-muted">OMR Engine</dt>
                      <dd className="font-medium text-ink capitalize">{job.omr_engine_used || 'N/A'}</dd>
                    </div>
                    <div>
                      <dt className="text-ink-muted">Audio Engine</dt>
                      <dd className="font-medium text-ink capitalize">{job.audio_engine_used || 'N/A'}</dd>
                    </div>
                    <div>
                      <dt className="text-ink-muted">Pages</dt>
                      <dd className="font-medium text-ink">{job.page_count}</dd>
                    </div>
                    <div>
                      <dt className="text-ink-muted">Processing Time</dt>
                      <dd className="font-medium text-ink">{job.duration_seconds ? `${job.duration_seconds.toFixed(1)}s` : 'N/A'}</dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-ink-muted">Options Used</dt>
                      <dd className="font-medium text-ink">
                        {Object.entries(job.options)
                          .filter(([, v]) => v !== false && v !== null && v !== '')
                          .map(([k, v]) => `${k}: ${v}`)
                          .join(', ') || 'Defaults'}
                      </dd>
                    </div>
                  </dl>
                </CardContent>
              </Card>
            </div>

            {/* Sidebar */}
            <div className="hidden lg:block">
              <div className="sticky top-24 space-y-6">
                {/* Quick Actions */}
                <Card>
                  <CardHeader>
                    <CardTitle>Quick Actions</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <Button variant="primary" className="w-full" onClick={() => pdfDownload.mutate()} disabled={pdfDownload.isPending}>
                      <Download className="w-4 h-4" />
                      <span>Download PDF</span>
                    </Button>
                    <Button variant="secondary" className="w-full" onClick={() => xmlDownload.mutate()} disabled={xmlDownload.isPending}>
                      <FileText className="w-4 h-4" />
                      <span>Download MusicXML</span>
                    </Button>
                    <Button variant="ghost" className="w-full" onClick={() => navigate(`/library/${job.id}`)}>
                      <Music className="w-4 h-4" />
                      <span>View in Library</span>
                    </Button>
                  </CardContent>
                </Card>

                {/* Metadata */}
                <Card>
                  <CardHeader>
                    <CardTitle>Score Metadata</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <dl className="grid grid-cols-2 gap-3 text-sm">
                      <div>
                        <dt className="text-ink-muted">Title</dt>
                        <dd className="font-medium text-ink truncate">{title}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-muted">Composer</dt>
                        <dd className="font-medium text-ink truncate">{job.options.composer || '—'}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-muted">Key</dt>
                        <dd className="font-medium text-ink">{job.options.override_key || 'Auto'}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-muted">Time</dt>
                        <dd className="font-medium text-ink">{job.options.override_time || 'Auto'}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-muted">Transpose</dt>
                        <dd className="font-medium text-ink">{job.options.transpose_semitones >= 0 ? '+' : ''}{job.options.transpose_semitones}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-muted">Cutoff Labels</dt>
                        <dd className="font-medium text-ink">{job.options.mark_cutoffs ? 'On' : 'Off'}</dd>
                      </div>
                    </dl>
                  </CardContent>
                </Card>

                {/* Original File Info */}
                <Card>
                  <CardHeader>
                    <CardTitle>Original File</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm">
                    <div className="flex justify-between">
                      <dt className="text-ink-muted">Filename</dt>
                      <dd className="font-medium text-ink truncate max-w-[150px]">{job.original_filename}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-ink-muted">Size</dt>
                      <dd className="font-medium text-ink">{formatFileSize(job.original_file_size)}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-ink-muted">Type</dt>
                      <dd className="font-medium text-ink">{job.original_content_type}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-ink-muted">Uploaded</dt>
                      <dd className="font-medium text-ink">{formatRelativeTime(job.created_at)}</dd>
                    </div>
                  </CardContent>
                </Card>
              </div>
            </div>
          </div>
        </div>
      </main>

      <Footer />
    </div>
  )
}