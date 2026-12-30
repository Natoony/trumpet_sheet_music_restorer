import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { messageOf, Notice } from '../components/Notice'
import { PdfPages } from '../components/PdfPages'
import { StaffProgress } from '../components/StaffProgress'
import { api, ApiError, fetchFile, type JobDetail } from '../lib/api'
import { safeFilename, saveFile } from '../lib/platform'
import { isRunning, useJob } from '../lib/useJob'

const STEPS: Record<string, string> = {
  Starting: 'Getting ready',
  load: 'Opening the file',
  omr: 'Reading the notes',
  page: 'Cleaning up the page',
  reconstruct: 'Putting the trumpet part together',
  engrave: 'Engraving the new part',
  transcribe: 'Listening for notes',
  musicxml: 'Writing the notes down',
  rebuild: 'Putting the trumpet part together',
  complete: 'Finishing',
}

/** Steps arrive as names such as "omr_2", where the number is the page. */
export function describeStep(job: Pick<JobDetail, 'status' | 'current_step'>) {
  if (job.status === 'pending' || job.status === 'queued') return 'Waiting for the score ahead of it'
  const [, name, page] = /^(.*?)(?:_(\d+))?$/.exec(job.current_step ?? '') ?? []
  const text = STEPS[name] ?? 'Working on it'
  return page ? `${text}, page ${page}` : text
}

export default function Score() {
  const { id = '' } = useParams()
  const { data: job, error } = useJob(id)

  if (error instanceof ApiError && (error.status === 404 || error.status === 403 || error.status === 422)) {
    return (
      <>
        <h1>This score is not here</h1>
        <p className="mt-3">It may have been deleted. <Link className="link" to="/">See your scores</Link></p>
      </>
    )
  }
  if (!job) return error ? <Notice>{messageOf(error)}</Notice> : <p className="text-ink-soft">Opening the score…</p>
  if (isRunning(job.status)) return <Working job={job} />
  if (job.status === 'completed') return <Finished job={job} />
  return (
    <div className="max-w-[720px]">
      <h1>{job.title}</h1>
      <div className="mt-5">
        {job.status === 'failed' ? (
          <Notice>{job.error_message ?? 'This file could not be read.'}</Notice>
        ) : (
          <p>You cancelled this one.</p>
        )}
      </div>
      {job.status === 'failed' && (
        <p className="mt-5 max-w-prose">
          A flat, evenly lit photo with the whole page in frame helps most. If the print is faint, open “If the page is hard
          to read” and have it read four times.
        </p>
      )}
      <div className="mt-6 flex flex-wrap gap-3">
        <Link className="btn btn-primary" to="/scan">Try another file</Link>
        <Delete job={job} />
      </div>
      <Log job={job} />
    </div>
  )
}

function Working({ job }: { job: JobDetail }) {
  const client = useQueryClient()
  const [error, setError] = useState('')
  const [stopping, setStopping] = useState(false)
  const cancel = async () => {
    setStopping(true)
    try {
      await api(`/jobs/${job.id}/cancel`, { method: 'POST' })
    } catch (problem) {
      setError(messageOf(problem))
      setStopping(false)
    }
    await client.invalidateQueries({ queryKey: ['job', job.id] })
  }
  const step = describeStep(job)
  return (
    <div className="max-w-[720px]">
      <h1>{job.title}</h1>
      <div className="mt-8">
        <StaffProgress percent={job.progress} label={`Progress of ${job.title}`} />
      </div>
      <p className="mt-3 font-semibold" aria-live="polite">{step}</p>
      <p className="mt-1 max-w-prose text-ink-soft">
        {job.job_type === 'image' ? 'A page takes a few minutes, and longer when it is read four times.' : 'This takes about as long as the recording.'}{' '}
        You can leave this page. The score will be waiting for you.
      </p>
      {error && <div className="mt-5"><Notice>{error}</Notice></div>}
      <button className="btn btn-secondary mt-6" onClick={cancel} disabled={stopping}>{stopping ? 'Cancelling…' : 'Cancel'}</button>
      <Log job={job} />
    </div>
  )
}

function Finished({ job }: { job: JobDetail }) {
  const [error, setError] = useState('')
  const [saving, setSaving] = useState('')
  // Links expire after an hour, so the PDF is fetched once and kept while the page is open.
  const pdf = useQuery({
    queryKey: ['pdf', job.id],
    queryFn: () => fetchFile(job.output_pdf_url!),
    staleTime: Infinity,
    enabled: !!job.output_pdf_url,
  })

  const save = async (kind: 'pdf' | 'xml') => {
    setSaving(kind)
    setError('')
    try {
      const { url } = await api<{ url: string }>(`/jobs/${job.id}/download/${kind}`)
      await saveFile(await fetchFile(url), safeFilename(job.title, kind === 'pdf' ? 'pdf' : 'musicxml'))
    } catch (problem) {
      setError(messageOf(problem))
    }
    setSaving('')
  }

  return (
    <>
      <h1>{job.title}</h1>
      <p className="mt-2 max-w-prose text-ink-soft">
        Check it against the original before you play from it. To correct a note, open the MusicXML file in MuseScore or
        another notation program.
      </p>
      <div className="mt-6 flex flex-wrap gap-3">
        <button className="btn btn-primary" onClick={() => save('pdf')} disabled={!!saving}>
          {saving === 'pdf' ? 'Saving…' : 'Save PDF'}
        </button>
        <button className="btn btn-secondary" onClick={() => save('xml')} disabled={!!saving}>
          {saving === 'xml' ? 'Saving…' : 'Save MusicXML'}
        </button>
        <Delete job={job} />
      </div>
      {(error || pdf.error) && <div className="mt-5"><Notice>{error || messageOf(pdf.error)}</Notice></div>}
      <div className="mt-8">
        {pdf.data ? <PdfPages file={pdf.data} title={job.title} /> : !pdf.error && <p className="text-ink-soft">Opening the PDF…</p>}
      </div>
    </>
  )
}

function Delete({ job }: { job: JobDetail }) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const remove = async () => {
    if (!window.confirm(`Delete “${job.title}” and its files? This cannot be undone.`)) return
    setBusy(true)
    try {
      await api(`/jobs/${job.id}`, { method: 'DELETE' })
    } catch (problem) {
      window.alert(messageOf(problem))
      return setBusy(false)
    }
    void client.invalidateQueries({ queryKey: ['jobs'] })
    navigate('/', { replace: true })
  }
  return <button className="btn btn-quiet" onClick={remove} disabled={busy}>Delete</button>
}

function Log({ job }: { job: JobDetail }) {
  if (!job.logs.length) return null
  return (
    <details className="mt-8 border-t border-line pt-1">
      <summary className="flex min-h-[44px] cursor-pointer items-center font-semibold">What the server did</summary>
      <ol className="space-y-1 text-[0.9375rem] text-ink-soft">
        {job.logs.map((line, index) => <li key={index} className="break-words">{line}</li>)}
      </ol>
    </details>
  )
}
