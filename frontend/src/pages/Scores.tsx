import { useDeferredValue, useState } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { messageOf, Notice } from '../components/Notice'
import { api, type Job, type JobPage } from '../lib/api'
import { isRunning } from '../lib/useJob'

const PAGE = 20
const day = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

function describe(job: Job) {
  if (job.status === 'failed') return 'Could not be read'
  if (job.status === 'cancelled') return 'Cancelled'
  if (job.status === 'pending' || job.status === 'queued') return 'Waiting its turn'
  if (job.status === 'processing') return `Working, ${job.progress}% done`
  if (job.job_type === 'audio') return 'From a recording'
  return job.page_count === 1 ? '1 page' : `${job.page_count} pages`
}

export function Scores() {
  const [search, setSearch] = useState('')
  const wanted = useDeferredValue(search.trim())
  const { data, error, isPending, isFetching, refetch, hasNextPage, fetchNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: ['jobs', wanted],
    queryFn: ({ pageParam }) => api<JobPage>('/jobs', { query: { search: wanted, limit: PAGE, offset: pageParam } }),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + PAGE < last.total ? last.offset + PAGE : undefined),
    placeholderData: (previous) => previous,
    refetchInterval: ({ state }) =>
      state.data?.pages.some((page) => page.items.some((job) => isRunning(job.status))) ? 5000 : false,
  })
  const jobs = data?.pages.flatMap((page) => page.items) ?? []

  if (error) {
    return (
      <>
        <h1>Your scores</h1>
        <div className="mt-6"><Notice>{messageOf(error)}</Notice></div>
        <button className="btn btn-secondary mt-6" onClick={() => refetch()} disabled={isFetching}>Try again</button>
      </>
    )
  }
  if (isPending) return <p className="text-ink-soft">Opening your scores…</p>

  if (!jobs.length && !wanted) {
    return (
      <div className="max-w-prose">
        <h1>No scores yet</h1>
        <p className="mt-3">
          Lay a page flat in good light and take its picture, or choose a scan. The finished part will be kept here.
        </p>
        <Link className="btn btn-primary mt-6" to="/scan">Scan a page</Link>
      </div>
    )
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1>Your scores</h1>
        <Link className="btn btn-primary hidden sm:inline-flex" to="/scan">Scan a page</Link>
      </div>
      <input
        type="search"
        className="field mt-6"
        placeholder="Find a title"
        aria-label="Find a title"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      {jobs.length ? (
        <ul className="mt-4 divide-y divide-line">
          {jobs.map((job) => (
            <li key={job.id}>
              <Link to={`/scores/${job.id}`} className="group flex items-baseline justify-between gap-6 py-4">
                <span className="min-w-0">
                  <span className="line-clamp-2 break-words font-serif text-lg font-semibold leading-snug group-hover:text-brass-deep">
                    {job.title}
                  </span>
                  <span className={job.status === 'failed' ? 'text-danger-ink' : 'text-ink-soft'}>{describe(job)}</span>
                </span>
                <time className="shrink-0 text-[0.9375rem] text-ink-soft" dateTime={job.created_at}>
                  {day.format(new Date(job.created_at))}
                </time>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-6">No title matches “{wanted}”.</p>
      )}
      {hasNextPage && (
        <button className="btn btn-secondary mt-6" disabled={isFetchingNextPage} onClick={() => fetchNextPage()}>
          {isFetchingNextPage ? 'Loading…' : 'Show older scores'}
        </button>
      )}
    </>
  )
}
