import { useCallback, useEffect, useRef, useState } from 'react'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Play, Square } from 'lucide-react'
import { Field, Tempo } from '../components/Fields'
import { InstrumentPicker } from '../components/InstrumentPicker'
import { messageOf, Notice } from '../components/Notice'
import { PdfPages } from '../components/PdfPages'
import { StaffProgress } from '../components/StaffProgress'
import { OutOfRange, ToCheck, type BarsToCheck } from '../components/ToCheck'
import { api, ApiError, fetchFile, type JobDetail } from '../lib/api'
import { CONCERT, instrumentOf, type Instrument, type NoteOutOfRange } from '../lib/instruments'
import { readMusicXml } from '../lib/musicxml'
import { partFilename, saveFile } from '../lib/platform'
import { playScore } from '../lib/scribe/audio'
import { isRunning, useJob } from '../lib/useJob'

interface PartDetail {
  out_of_range: NoteOutOfRange[]
  to_check: BarsToCheck[]
}

const STEPS: Record<string, string> = {
  Starting: 'Getting ready',
  load: 'Opening the file',
  omr: 'Reading the notes',
  page: 'Cleaning up the page',
  reconstruct: 'Putting the score together',
  engrave: 'Engraving the new part',
  transcribe: 'Listening for notes',
  musicxml: 'Writing the notes down',
  rebuild: 'Putting the score together',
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
  const { data: job, error, isFetching, refetch } = useJob(id)

  if (error instanceof ApiError && (error.status === 404 || error.status === 403 || error.status === 422)) {
    return (
      <>
        <h1>This score is not here</h1>
        <p className="mt-3">It may have been deleted. <Link className="link" to="/">See your scores</Link></p>
      </>
    )
  }
  if (!job && error) {
    return (
      <>
        <h1>This score could not be opened</h1>
        <div className="mt-6"><Notice>{messageOf(error)}</Notice></div>
        <div className="mt-6 flex flex-wrap items-center gap-3">
          <button className="btn btn-secondary" onClick={() => refetch()} disabled={isFetching}>Try again</button>
          <Link className="btn btn-quiet" to="/">See your scores</Link>
        </div>
      </>
    )
  }
  if (!job) return <p className="text-ink-soft">Opening the score…</p>
  if (isRunning(job.status)) return <Working job={job} />
  if (job.status === 'completed') return <Finished job={job} />
  return (
    <div className="max-w-[720px]">
      <h1 className="break-words">{job.title}</h1>
      <div className="mt-5">
        {job.status === 'failed' ? (
          <Notice>{job.error_message ?? 'This file could not be read.'}</Notice>
        ) : (
          <p>You cancelled this one.</p>
        )}
      </div>
      {job.status === 'failed' && (
        <p className="mt-5 max-w-prose">
          Another photo may work better: press the page flat, hold the camera straight above it and fill the frame. If the
          print is faint, open “If the page is hard to read” and have it read four times.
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

function Elapsed({ since }: { since: string }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  const seconds = Math.max(0, Math.floor((now - Date.parse(since)) / 1000))
  return <>{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}</>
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
      <h1 className="break-words">{job.title}</h1>
      <div className="mt-8">
        <StaffProgress percent={job.progress} label={`Progress of ${job.title}`} />
      </div>
      <p className="mt-3 font-semibold" aria-live="polite">{step}</p>
      {job.started_at && (
        <p className="mt-1 tabular-nums text-ink-soft">Running for <Elapsed since={job.started_at} /></p>
      )}
      <p className="mt-4 max-w-prose text-ink-soft">
        {job.started_at && job.job_type === 'image' && 'The note above stands still while a page is being read. '}
        {job.job_type === 'image' ? 'A page can take from one to twenty minutes, depending on the computer that reads it.' : 'This takes about as long as the recording.'}{' '}
        You can leave this page. The score will be waiting for you.
      </p>
      {error && <div className="mt-5"><Notice>{error}</Notice></div>}
      <button className="btn btn-secondary mt-6" onClick={cancel} disabled={stopping}>{stopping ? 'Cancelling…' : 'Cancel'}</button>
      <Log job={job} />
    </div>
  )
}

function Finished({ job }: { job: JobDetail }) {
  const [params, setParams] = useSearchParams()
  const instrument = instrumentOf(params.get('for')) ?? CONCERT
  const [error, setError] = useState('')
  const [saving, setSaving] = useState('')
  const [naming, setNaming] = useState(false) // a new composer is on its way to the server
  const [bpm, setBpm] = useState<number>()
  const path = `/jobs/${job.id}/parts/${instrument.id}`
  const kept = { staleTime: Infinity, placeholderData: keepPreviousData }
  const pdf = useQuery({ queryKey: ['pdf', path, job.options.composer], queryFn: () => fetchFile(`${path}/pdf`), ...kept })
  const part = useQuery({ queryKey: ['part', path], queryFn: () => api<PartDetail>(path), ...kept })
  const writing = pdf.isPlaceholderData // the last instrument stays on screen until the new one is ready

  const save = async (kind: 'pdf' | 'musicxml') => {
    setSaving(kind)
    setError('')
    try {
      const file = kind === 'pdf' ? pdf.data! : await fetchFile(`${path}/xml`)
      await saveFile(file, partFilename(job.title, instrument, kind))
    } catch (problem) {
      setError(messageOf(problem))
    }
    setSaving('')
  }

  return (
    <>
      <h1 className="break-words">{job.title}</h1>
      <div className="mt-6 grid max-w-[720px] gap-5 sm:grid-cols-2">
        <InstrumentPicker
          label="Show for"
          value={instrument.id}
          onChange={(id) => setParams(id === CONCERT.id ? {} : { for: id }, { replace: true })}
          hint={instrument === CONCERT ? 'Concert pitch is the notes as they sound. Choose an instrument to transpose them.' : undefined}
        />
        <Composer key={job.id} job={job} saving={naming} onSaving={setNaming} />
      </div>
      <div className="mt-6 flex flex-wrap gap-3">
        <button className="btn btn-primary" onClick={() => save('pdf')} disabled={!!saving || naming || writing || !pdf.data}>
          {saving === 'pdf' ? 'Saving…' : 'Save PDF'}
        </button>
        <button className="btn btn-secondary" onClick={() => save('musicxml')} disabled={!!saving || naming}>
          {saving === 'musicxml' ? 'Saving…' : 'Save MusicXML'}
        </button>
        <Delete job={job} />
      </div>
      <Player key={instrument.id} job={job} instrument={instrument} bpm={bpm} onTempo={setBpm} />
      <p className="mt-6 max-w-prose text-ink-soft">
        Check it against the original before you play from it. To correct a note, open the MusicXML file in MuseScore or
        another notation program.
      </p>
      <div className="mt-6 space-y-5">
        {error && <Notice>{error}</Notice>}
        {pdf.error && <Notice>The score could not be written out. {messageOf(pdf.error)}</Notice>}
        {part.error && <Notice>The list of bars to check could not be loaded. {messageOf(part.error)}</Notice>}
        {(pdf.error || part.error) && (
          <button className="btn btn-secondary" disabled={pdf.isFetching || part.isFetching} onClick={() => {
            if (pdf.error) void pdf.refetch()
            if (part.error) void part.refetch()
          }}>
            Try again
          </button>
        )}
        {part.data && !part.isPlaceholderData && <OutOfRange notes={part.data.out_of_range} instrument={instrument} />}
        {part.data && <ToCheck items={part.data.to_check} />}
      </div>
      <p className="mt-6 min-h-[1.6em] text-ink-soft" role="status">
        {(writing || pdf.isPending) && !pdf.error && `Writing it out for ${instrument.name}…`}
      </p>
      <div className={`mt-2 transition-opacity ${writing ? 'opacity-40' : ''}`} aria-busy={writing}>
        {pdf.data && !pdf.error && <PdfPages file={pdf.data} title={job.title} />}
      </div>
    </>
  )
}

/** Saved when you leave the field, and printed on the next copy of the score. */
function Composer({ job, saving, onSaving }: { job: JobDetail; saving: boolean; onSaving: (saving: boolean) => void }) {
  const client = useQueryClient()
  const [error, setError] = useState('')
  const saved = job.options.composer ?? ''
  const save = async (name: string) => {
    setError('')
    if (name.trim() === saved) return
    onSaving(true)
    try {
      client.setQueryData(['job', job.id], await api<JobDetail>(`/jobs/${job.id}`, { method: 'PATCH', json: { composer: name } }))
    } catch (problem) {
      setError(`The composer was not saved. ${messageOf(problem)}`)
    }
    onSaving(false)
  }
  return (
    <div>
      <Field
        label="Composer"
        hint={saving ? 'Saving…' : 'Printed at the top right.'}
        readOnly={saving}
        maxLength={200}
        defaultValue={saved}
        onBlur={(event) => save(event.target.value)}
        onKeyDown={(event) => event.key === 'Enter' && event.currentTarget.blur()}
      />
      {error && <div className="mt-3"><Notice>{error}</Notice></div>}
    </div>
  )
}

const USUAL_TEMPO = 96

/** Plays the notes as they sound, whichever instrument they are written out for. */
function Player({ job, instrument, bpm, onTempo }: {
  job: JobDetail
  instrument: Instrument
  bpm?: number
  onTempo: (bpm: number) => void
}) {
  const [playing, setPlaying] = useState(false)
  const [bar, setBar] = useState<string>()
  const [error, setError] = useState('')
  const stopPlaying = useRef(() => {})
  const { data: tune, error: missing, isFetching, refetch } = useQuery({
    queryKey: ['tune', job.id],
    queryFn: async () => readMusicXml(await (await fetchFile(`/jobs/${job.id}/parts/${CONCERT.id}/xml`)).text()),
    staleTime: Infinity,
  })
  const tempo = bpm ?? tune?.bpm ?? USUAL_TEMPO

  const stop = useCallback(() => {
    stopPlaying.current()
    stopPlaying.current = () => {}
    setPlaying(false)
    setBar(undefined)
  }, [])
  useEffect(() => () => stopPlaying.current(), [])

  const play = () => {
    if (playing) return stop()
    setError('')
    setPlaying(true)
    stopPlaying.current = playScore(tune!.events, { bpm: tempo, swing: false }, 1, instrument.program, (index) => setBar(tune!.bars[index]), (problem) => {
      stop()
      if (problem) setError(messageOf(problem))
    })
  }

  return (
    <div className="mt-6">
      <div className="flex gap-4">
        {!missing && <div className="mt-8 w-44 shrink-0">{/* level with the tempo field, below its label */}
          <button className="btn btn-secondary" onClick={play} disabled={!tune?.events.length}>
            {playing ? <Square size={16} fill="currentColor" aria-hidden /> : <Play size={16} fill="currentColor" aria-hidden />}
            {playing ? 'Stop' : 'Play the score'}
          </button>
          {playing && <p className="hint tabular-nums">{bar === undefined ? 'Getting the sound ready…' : bar === '0' ? 'Pickup' : `Bar ${bar}`}</p>}
        </div>}
        <div className="max-w-[11rem]">
          <Tempo bpm={tempo} hint="Quarter notes a minute." onChange={(wanted) => { stop(); onTempo(wanted) }} />
        </div>
      </div>
      {(error || missing) && <div className="mt-3"><Notice>{error || `The notes to play could not be loaded. ${messageOf(missing)}`}</Notice></div>}
      {missing && <button className="btn btn-secondary mt-3" onClick={() => refetch()} disabled={isFetching}>Try again</button>}
    </div>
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
