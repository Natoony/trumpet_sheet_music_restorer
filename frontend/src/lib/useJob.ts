import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, watchJob, type JobDetail, type JobStatus } from './api'

export const isRunning = (status: JobStatus) => status === 'pending' || status === 'queued' || status === 'processing'

/** A job that stays current: live over a WebSocket, or by asking every few seconds without one. */
export function useJob(id: string) {
  const client = useQueryClient()
  const [live, setLive] = useState(false)

  const query = useQuery({
    queryKey: ['job', id],
    queryFn: () => api<JobDetail>(`/jobs/${id}`),
    refetchInterval: ({ state }) => (state.data && isRunning(state.data.status) && !live ? 3000 : false),
  })
  const running = !!query.data && isRunning(query.data.status)

  useEffect(() => {
    if (!running) return
    const stop = watchJob(
      id,
      (update) => {
        setLive(true)
        // The final state comes from the refetch in onClose, because it includes the finished title and page count.
        if (update.status && isRunning(update.status)) {
          client.setQueryData<JobDetail>(['job', id], (job) => job && { ...job, ...update })
        }
      },
      () => {
        setLive(false)
        client.invalidateQueries({ queryKey: ['job', id] })
        client.invalidateQueries({ queryKey: ['jobs'] })
      },
    )
    return () => {
      setLive(false)
      stop()
    }
  }, [id, running, client])

  return query
}
