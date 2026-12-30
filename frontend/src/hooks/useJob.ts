import { useEffect, useRef, useCallback, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api, type JobDetail } from '../lib/api'
import { wsManager } from '../lib/websocket'
import { JobProgressUpdate } from '../schemas/job'

export function useJobList(params?: JobListParams) {
  return useQuery({
    queryKey: ['jobs', params],
    queryFn: () => api.listJobs(params),
    staleTime: 10_000,
  })
}

export function useJobDetail(jobId: string | null) {
  return useQuery({
    queryKey: ['job', jobId],
    queryFn: () => api.getJob(jobId!),
    enabled: !!jobId,
    staleTime: 5_000,
  })
}

export function useCreateJob() {
  const queryClient = useQueryClient()
  const { addJobToHistory } = useJobStore()

  return useMutation({
    mutationFn: (formData: FormData) => api.createJob(formData),
    onSuccess: (newJob) => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] })
      addJobToHistory(newJob)
    },
  })
}

export function useCancelJob() {
  const queryClient = useQueryClient()
  const { updateJobInHistory } = useJobStore()

  return useMutation({
    mutationFn: (jobId: string) => api.cancelJob(jobId),
    onSuccess: (_, jobId) => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] })
      queryClient.invalidateQueries({ queryKey: ['job', jobId] })
      updateJobInHistory(jobId, { status: 'cancelled' })
    },
  })
}

export function useJobWebSocket(jobId: string | null) {
  const { setProgressUpdate, setCurrentJob, updateJobInHistory } = useJobStore()
  const wsRef = useRef<ReturnType<typeof wsManager.getConnection> | null>(null)

  useEffect(() => {
    if (!jobId) {
      if (wsRef.current) {
        wsRef.current.disconnect()
        wsRef.current = null
      }
      return
    }

    const ws = wsManager.getConnection(jobId)
    wsRef.current = ws

    const unsubscribe = ws.subscribe((update: JobProgressUpdate) => {
      setProgressUpdate(update)
      updateJobInHistory(update.job_id, {
        status: update.status,
        progress: update.progress,
        current_step: update.current_step,
        error_message: update.error_message,
      })

      // If job completed or failed, fetch full details
      if (['completed', 'failed', 'cancelled'].includes(update.status)) {
        api.getJob(update.job_id).then((job) => {
          setCurrentJob(job)
        })
      }
    })

    ws.connect().catch((err) => {
      console.error('WebSocket connection failed:', err)
      // Fallback to polling
      startPolling(jobId)
    })

    return () => {
      unsubscribe()
      ws.disconnect()
      wsManager.removeConnection(jobId)
      wsRef.current = null
    }
  }, [jobId, setProgressUpdate, setCurrentJob, updateJobInHistory])

  const startPolling = useCallback((id: string) => {
    const interval = setInterval(async () => {
      try {
        const job = await api.getJob(id)
        setCurrentJob(job)
        updateJobInHistory(id, {
          status: job.status,
          progress: job.progress,
          current_step: job.current_step,
          error_message: job.error_message,
        })

        if (['completed', 'failed', 'cancelled'].includes(job.status)) {
          clearInterval(interval)
        }
      } catch (e) {
        console.error('Polling failed:', e)
      }
    }, 2000)

    return () => clearInterval(interval)
  }, [setCurrentJob, updateJobInHistory])

  return { isConnected: wsRef.current?.isConnected ?? false }
}

export function useJobProgress(jobId: string | null) {
  const { progressUpdate } = useJobStore()
  const [localProgress, setLocalProgress] = useState<JobProgressUpdate | null>(null)

  useEffect(() => {
    if (progressUpdate?.job_id === jobId) {
      setLocalProgress(progressUpdate)
    }
  }, [progressUpdate, jobId])

  return localProgress
}

export function usePdfDownload(jobId: string) {
  return useMutation({
    mutationFn: () => api.getPdfDownloadUrl(jobId),
    onSuccess: (data) => {
      window.open(data.url, '_blank')
    },
  })
}

export function useXmlDownload(jobId: string) {
  return useMutation({
    mutationFn: () => api.getXmlDownloadUrl(jobId),
    onSuccess: (data) => {
      window.open(data.url, '_blank')
    },
  })
}