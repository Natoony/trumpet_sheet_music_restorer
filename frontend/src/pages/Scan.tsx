import { useEffect, useState, type ChangeEvent, type DragEvent, type FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Camera, FileUp } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { Check, Choice, Field } from '../components/Fields'
import { InstrumentPicker } from '../components/InstrumentPicker'
import { messageOf, Notice } from '../components/Notice'
import { api, type JobDetail } from '../lib/api'
import { instrumentOf } from '../lib/instruments'
import { useSession } from '../lib/session'
import { ACCEPT, prepareUpload, type Upload } from '../lib/upload'

const KEYS = [
  ['', 'Read it from the page'],
  ['C', 'C major or A minor'], ['G', 'G major or E minor'], ['D', 'D major or B minor'], ['A', 'A major or F♯ minor'],
  ['E', 'E major or C♯ minor'], ['B', 'B major'], ['F#', 'F♯ major'], ['F', 'F major or D minor'],
  ['Bb', 'B♭ major or G minor'], ['Eb', 'E♭ major or C minor'], ['Ab', 'A♭ major or F minor'],
  ['Db', 'D♭ major or B♭ minor'], ['Gb', 'G♭ major'],
] as const
const TIMES = ['4/4', '3/4', '2/4', '2/2', '6/8', '3/8', '12/8', '5/4', '7/8']
const WRITTEN_FOR = 'written-for' // remembered on this device, because most people scan for one instrument

const fileSize = (bytes: number) =>
  bytes < 100_000 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`

export function Scan() {
  const user = useSession((s) => s.user)
  const navigate = useNavigate()
  const client = useQueryClient()
  const [upload, setUpload] = useState<Upload | null>(null)
  const [preview, setPreview] = useState('')
  const [writtenFor, setWrittenFor] = useState(() => instrumentOf(localStorage.getItem(WRITTEN_FOR))?.id ?? '')
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!upload || !/jpeg|png|bmp/.test(upload.file.type)) return setPreview('')
    const url = URL.createObjectURL(upload.file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [upload])

  const choose = (file?: File) => {
    if (!file) return
    try {
      setUpload(prepareUpload(file))
      setError('')
    } catch (problem) {
      setError(messageOf(problem))
    }
  }
  const pick = (event: ChangeEvent<HTMLInputElement>) => {
    choose(event.target.files?.[0])
    event.target.value = '' // so the same file can be picked again
  }
  const drop = (event: DragEvent) => {
    event.preventDefault()
    setDragging(false)
    choose(event.dataTransfer.files[0])
  }

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!upload) return
    const form = new FormData(event.currentTarget)
    const value = (name: string) => String(form.get(name) ?? '').trim() || null
    const shared = { title: value('title'), composer: value('composer') }
    const options =
      upload.kind === 'image'
        ? {
            ...shared,
            written_for: writtenFor,
            override_key: value('key'),
            override_time: value('time'),
            do_deskew: form.has('deskew'),
            do_torn: form.has('torn'),
            do_blurry: form.has('blurry'),
            mark_cutoffs: form.has('cutoffs'),
            thorough: form.has('thorough'),
          }
        : { ...shared, tempo_hint_bpm: Number(value('tempo')) || null, time_signature_hint: value('time') }

    const body = new FormData()
    body.set('job_type', upload.kind)
    body.set('options', JSON.stringify(options))
    body.set('file', upload.file)
    if (upload.kind === 'image') localStorage.setItem(WRITTEN_FOR, writtenFor)
    setBusy(true)
    setError('')
    try {
      const job = await api<JobDetail>('/jobs', { method: 'POST', body })
      client.setQueryData(['job', job.id], job)
      void client.invalidateQueries({ queryKey: ['jobs'] })
      navigate(`/scores/${job.id}`)
    } catch (problem) {
      setError(messageOf(problem))
      setBusy(false)
    }
  }

  const left = user ? Math.max(user.usage_limit - user.usage_today, 0) : null

  return (
    <div className="max-w-[720px]">
      <h1>Scan a page</h1>
      <p className="mt-3 max-w-prose text-ink-soft">
        Use printed music with one part on each staff. One line of notes is kept, so chords and piano left hands are
        left out. For several pages, choose one PDF.
      </p>
      <div className="mt-6 space-y-6">
        {error && <Notice>{error}</Notice>}

        <div
          onDragOver={(event) => {
            event.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={drop}
          className={`rounded border border-dashed p-5 transition-colors sm:p-8 ${dragging ? 'border-brass bg-brass-pale' : 'border-ink-soft/50'}`}
        >
          {upload && (
            <div className="mb-5 flex items-center gap-4">
              {preview && <img src={preview} alt="" className="sheet h-28 w-20 object-cover object-top" />}
              <div className="min-w-0">
                <p className="truncate font-serif text-lg font-semibold">{upload.file.name}</p>
                <p className="text-ink-soft">
                  {fileSize(upload.file.size)}{upload.kind === 'audio' && ', recording'}
                </p>
              </div>
            </div>
          )}
          <div className="flex flex-wrap gap-3">
            <label className={`btn ${upload ? 'btn-secondary' : 'btn-primary'} cursor-pointer focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-brass`}>
              <FileUp size={18} aria-hidden />
              {upload ? 'Choose another file' : 'Choose a file'}
              <input type="file" className="sr-only" accept={ACCEPT} onChange={pick} disabled={busy} />
            </label>
            <label className="btn btn-secondary cursor-pointer focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-brass [@media(pointer:fine)]:hidden">
              <Camera size={18} aria-hidden />
              Take a photo
              <input type="file" className="sr-only" accept="image/jpeg,image/png" capture="environment" onChange={pick} disabled={busy} />
            </label>
          </div>
          {!upload && (
            <p className="mt-4 text-[0.9375rem] text-ink-soft">
              JPEG, PNG, TIFF or PDF, up to 100 MB. A recording works too, as MP3, WAV, FLAC, OGG or M4A.
            </p>
          )}
        </div>

        {upload && (
          <form onSubmit={submit} className="space-y-6">
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Title (optional)" name="title" maxLength={200} hint="Printed at the top. The file name is used if you leave it empty." />
              <Field label="Composer (optional)" name="composer" maxLength={200} hint="Printed at the top right." />
            </div>
            {upload.kind === 'image' ? (
              <>
                <InstrumentPicker
                  label="Written for"
                  value={writtenFor}
                  onChange={setWrittenFor}
                  required
                  hint="The instrument named on the page. The notes alone do not show it. For piano, flute, violin or anything else that sounds as written, Concert pitch is right too."
                />
                <details className="border-y border-line py-1">
                  <summary className="flex min-h-[44px] cursor-pointer items-center font-semibold">If the page is hard to read</summary>
                  <div className="space-y-5 pb-5 pt-2">
                    <div className="grid gap-5 sm:grid-cols-2">
                      <Choice label="Key printed on the page" name="key" options={KEYS} />
                      <Choice label="Time signature" name="time" options={[['', 'Read it from the page'], ...TIMES.map((t) => [t, t] as const)]} />
                    </div>
                    <div>
                      <Check label="Read it four times and keep the best" hint="Finds more notes on poor pages, and takes about four times as long." name="thorough" />
                      <Check label="Straighten a tilted page" name="deskew" defaultChecked />
                      <Check label="Sharpen blurred print" name="blurry" defaultChecked />
                      <Check label="Repair torn edges" name="torn" defaultChecked />
                      <Check label="Mark bars that run off the page" name="cutoffs" />
                    </div>
                  </div>
                </details>
              </>
            ) : (
              <div className="grid gap-5 sm:grid-cols-2">
                <Field label="Tempo (optional)" name="tempo" type="number" inputMode="numeric" min={40} max={240} hint="Beats a minute, if you know it." />
                <Choice label="Time signature" name="time" options={[['', 'Work it out'], ...TIMES.map((t) => [t, t] as const)]} />
              </div>
            )}
            {upload.kind === 'audio' && (
              <p className="max-w-prose text-ink-soft">
                To see and correct the notes yourself, use <Link className="link" to="/transcribe">Transcribe</Link> instead.
              </p>
            )}
            <div className="flex flex-wrap items-center gap-4">
              <button className="btn btn-primary" disabled={busy}>
                {busy ? 'Uploading…' : upload.kind === 'image' ? 'Restore this page' : 'Write out this recording'}
              </button>
              {left !== null && left <= 5 && <p className="text-ink-soft">{left} of {user!.usage_limit} uploads left today</p>}
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
