import { useEffect } from 'react'
import { Link, useParams, useNavigate } from 'react-router-dom'
import { Music, Download, FileText, X, RotateCcw, Clock, AlertCircle, Loader2 } from 'lucide-react'
import { Header, Footer } from '../components/layout'
import { Button, Badge, Progress, Card } from '../components/ui'
import { ProgressRing, StepTimeline, LogStream } from '../components/job'
import { useJobDetail, useJobWebSocket, useCancelJob, usePdfDownload, useXmlDownload } from '../hooks'
import { api, type JobDetail } from '../lib/api'
import { cn, formatDuration, formatRelativeTime, getJobTypeLabel, getJobStatusColor } from '../lib/utils'
import { useJobStore } from '../store'

export function JobStatusPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { currentJob, setCurrentJob, updateJobInHistory } = useJobStore()
  const cancelJob = useCancelJob()
  const pdfDownload = usePdfDownload(id || '')
  const xmlDownload = useXmlDownload(id || '')

  const { data: job, isLoading, error, refetch } = useJobDetail(id || null)
  const { isConnected } = useJobWebSocket(id || null)

  // Sync with global store
  useEffect(() => {
    if (job) {
      setCurrentJob(job)
    }
  }, [job, setCurrentJob])

  const handleCancel = async () => {
    if (!id) return
    try {
      await cancelJob.mutateAsync(id)
      await refetch()
    } catch (e) {
      console.error('Cancel failed:', e)
    }
  }

  const handleRetry = async () => {
    if (!job) return
    navigate('/upload')
  }

  if (isLoading) {
    return (
      <div className="min-h-screen flex flex-col">
        <Header />
        <main className="flex-1 flex items-center justify-center">
          <div className="text-center">
            <div className="spinner-lg text-brass mx-auto mb-4" />
            <p className="text-ink-muted">Loading job status...</p>
          </div>
        </main>
        <Footer />
      </div>
    )
  }

  if (error || !job) {
    return (
      <div className="min-h-screen flex flex-col">
        <Header />
        <main className="flex-1 flex items-center justify-center">
          <div className="text-center p-8">
            <AlertCircle className="w-16 h-16 text-error-text mx-auto mb-4" />
            <h1 className="text-h2 font-semibold text-ink mb-2">Job Not Found</h1>
            <p className="text-ink-muted mb-6">The restoration job could not be found or has expired.</p>
            <Link to="/upload">
              <Button variant="primary" size="lg">
                <Music className="w-5 h-5" />
                Start New Restoration
              </Button>
            </Link>
          </div>
        </main>
        <Footer />
      </div>
    )
  }

  const isTerminal = ['completed', 'failed', 'cancelled'].includes(job.status)

  return (
    <div className="min-h-screen flex flex-col">
      <Header />

      <main className="flex-1">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8">
          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-8">
            <div>
              <Link to="/" className="text-ink-muted hover:text-brass text-sm mb-2 inline-block">
                ← Back to Home
              </Link>
              <h1 className="text-h2 font-semibold text-ink">
                {job.original_filename.replace(/\.[^/.]+$/, '').replace(/_/g, ' ')}
              </h1>
            </div>
            <div className="flex items-center gap-3">
              <Badge variant={job.status === 'completed' ? 'success' : job.status === 'failed' ? 'error' : 'warning'} size="lg">
                {job.status.charAt(0).toUpperCase() + job.status.slice(1)}
              </Badge>
              {isConnected && (
                <Badge variant="success" size="sm" dot>
                  Live
                </Badge>
              )}
            </div>
          </div>

          <div className="grid lg:grid-cols-[1fr_380px] gap-8">
            {/* Main Content */}
            <div className="space-y-6">
              {/* Progress Overview */}
              <Card>
                <CardContent className="p-6">
                  <div className="flex flex-col lg:flex-row lg:items-center gap-6">
                    <ProgressRing
                      progress={job.progress}
                      size={100}
                      strokeWidth={8}
                      status={job.status === 'failed' ? 'failed' : job.status === 'completed' ? 'completed' : 'processing'}
                    />
                    <div className="flex-1">
                      <Progress value={job.progress} size="lg" className="mb-4" />
                      <div className="flex flex-wrap items-center gap-4 text-sm text-ink-muted">
                        <span className="flex items-center gap-1">
                          <Clock className="w-4 h-4" />
                          {job.duration_seconds ? formatDuration(job.duration_seconds) : 'In progress...'}
                        </span>
                        <span className="flex items-center gap-1">
                          <Music className="w-4 h-4" />
                          {getJobTypeLabel(job.job_type)}
                        </span>
                        <span className="flex items-center gap-1">
                          {job.page_count && (
                            <>
                              <FileText className="w-4 h-4" />
                              {job.page_count} page(s)
                            </>
                          )}
                        </span>
                      </div>
                    </div>
                    {isTerminal && job.status === 'completed' && (
                      <div className="flex gap-3 lg:ml-auto">
                        <Button variant="primary" onClick={() => pdfDownload.mutate()} disabled={pdfDownload.isPending}>
                          <Download className="w-4 h-4" />
                          {pdfDownload.isPending ? 'Preparing...' : 'Download PDF'}
                        </Button>
                        <Button variant="secondary" onClick={() => xmlDownload.mutate()} disabled={xmlDownload.isPending}>
                          <FileText className="w-4 h-4" />
                          {xmlDownload.isPending ? 'Preparing...' : 'Download MusicXML'}
                        </Button>
                        <Button variant="ghost" onClick={() => navigate(`/library/${job.id}`)}>
                          View in Library
                        </Button>
                      </div>
                    )}
                    {job.status === 'failed' && (
                      <div className="lg:ml-auto">
                        <Button variant="primary" onClick={() => handleRetry()}>
                          <RotateCcw className="w-4 h-4" />
                          Try Again
                        </Button>
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>

              {/* Step Timeline */}
              <Card>
                <CardHeader>
                  <CardTitle>Processing Steps</CardTitle>
                </CardHeader>
                <CardContent>
                  <StepTimeline
                    currentStep={job.current_step}
                    stepsCompleted={job.steps_completed}
                  />
                </CardContent>
              </Card>

              {/* Processing Log */}
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <CardTitle>Processing Log</CardTitle>
                  <Badge variant="info">{job.logs.length} entries</Badge>
                </CardHeader>
                <CardContent className="p-0">
                  <LogStream logs={job.logs} autoScroll={!isTerminal} />
                </CardContent>
              </Card>

              {/* Error Details */}
              {job.status === 'failed' && job.error_message && (
                <Card className="border-error-border bg-error/30">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-error-text">
                      <AlertCircle className="w-5 h-5" />
                      Error Details
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <pre className="font-mono text-sm text-error-text whitespace-pre-wrap bg-ink/95 text-paper-2 p-4 rounded-xl">
                      {job.error_message}
                      {job.error_traceback && '\n\n' + job.error_traceback}
                    </pre>
                  </CardContent>
                </Card>
              )}
            </div>

            {/* Sidebar */}
            <div className="hidden lg:block">
              <div className="sticky top-24 space-y-6">
                {/* Job Info */}
                <Card>
                  <CardHeader>
                    <CardTitle>Job Information</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <dl className="grid grid-cols-2 gap-4 text-sm">
                      <div>
                        <dt className="text-ink-muted">Job ID</dt>
                        <dd className="font-mono text-ink break-all">{job.id.slice(0, 8)}...</dd>
                      </div>
                      <div>
                        <dt className="text-ink-muted">Type</dt>
                        <dd className="font-medium text-ink capitalize">{job.job_type}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-muted">Created</dt>
                        <dd className="font-medium text-ink">{formatRelativeTime(job.created_at)}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-muted">Status</dt>
                        <dd className="font-medium text-ink">
                          <Badge className={getJobStatusColor(job.status)}>{job.status}</Badge>
                        </dd>
                      </div>
                      {job.started_at && (
                        <div className="col-span-2">
                          <dt className="text-ink-muted">Started</dt>
                          <dd className="font-medium text-ink">{formatRelativeTime(job.started_at)}</dd>
                        </div>
                      )}
                      {job.completed_at && (
                        <div className="col-span-2">
                          <dt className="text-ink-muted">Completed</dt>
                          <dd className="font-medium text-ink">{formatRelativeTime(job.completed_at)}</dd>
                        </div>
                      )}
                      {job.duration_seconds && (
                        <div className="col-span-2">
                          <dt className="text-ink-muted">Duration</dt>
                          <dd className="font-medium text-ink">{formatDuration(job.duration_seconds)}</dd>
                        </div>
                      )}
                      {job.omr_engine_used && (
                        <div className="col-span-2">
                          <dt className="text-ink-muted">OMR Engine</dt>
                          <dd className="font-medium text-ink capitalize">{job.omr_engine_used}</dd>
                        </div>
                      )}
                      {job.audio_engine_used && (
                        <div className="col-span-2">
                          <dt className="text-ink-muted">Audio Engine</dt>
                          <dd className="font-medium text-ink capitalize">{job.audio_engine_used}</dd>
                        </div>
                      )}
                    </dl>
                  </CardContent>
                </Card>

                {/* Options Used */}
                <Card>
                  <CardHeader>
                    <CardTitle>Options Used</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <dl className="space-y-3 text-sm">
                      {Object.entries(job.options).map(([key, value]) => (
                        <div key={key} className="flex justify-between">
                          <dt className="text-ink-muted capitalize">{key.replace(/_/g, ' ')}</dt>
                          <dd className="font-medium text-ink">
                            {typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value)}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </CardContent>
                </Card>

                {/* Actions */}
                {!isTerminal && (
                  <Card className="bg-warning/30 border-warning-border">
                    <CardContent className="pt-0">
                      <Button
                        variant="secondary"
                        className="w-full"
                        onClick={handleCancel}
                        disabled={cancelJob.isPending}
                      >
                        {cancelJob.isPending ? (
                          <>
                            <Loader2 className="w-4 h-4 animate-spin" />
                            Cancelling...
                          </>
                        ) : (
                          'Cancel Job'
                        )}
                      </Button>
                    </CardContent>
                  </Card>
                )}
              </div>
            </div>
          </div>
        </div>
      </main>

      <Footer />
    </div>
  )
}