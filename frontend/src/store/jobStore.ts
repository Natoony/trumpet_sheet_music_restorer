import { create } from 'zustand'
import type { JobResponse, JobDetail, JobProgressUpdate } from '../lib/api'

interface JobState {
  currentJob: JobDetail | null
  jobHistory: JobResponse[]
  progressUpdate: JobProgressUpdate | null
  isPolling: boolean

  // Actions
  setCurrentJob: (job: JobDetail | null) => void
  setJobHistory: (jobs: JobResponse[]) => void
  addJobToHistory: (job: JobResponse) => void
  updateJobInHistory: (jobId: string, updates: Partial<JobResponse>) => void
  setProgressUpdate: (update: JobProgressUpdate | null) => void
  setPolling: (polling: boolean) => void
  clearCurrentJob: () => void
}

export const useJobStore = create<JobState>((set) => ({
  currentJob: null,
  jobHistory: [],
  progressUpdate: null,
  isPolling: false,

  setCurrentJob: (job) => set({ currentJob: job }),

  setJobHistory: (jobs) => set({ jobHistory: jobs }),

  addJobToHistory: (job) =>
    set((state) => ({
      jobHistory: [job, ...state.jobHistory].slice(0, 50),
    })),

  updateJobInHistory: (jobId, updates) =>
    set((state) => ({
      jobHistory: state.jobHistory.map((j) =>
        j.id === jobId ? { ...j, ...updates } : j
      ),
      currentJob:
        state.currentJob?.id === jobId
          ? { ...state.currentJob, ...updates }
          : state.currentJob,
    })),

  setProgressUpdate: (update) => set({ progressUpdate: update }),

  setPolling: (isPolling) => set({ isPolling }),

  clearCurrentJob: () => set({ currentJob: null, progressUpdate: null }),
}))

export const getJobStore = () => useJobStore.getState()
export const useCurrentJob = () => useJobStore((s) => s.currentJob)
export const useJobHistory = () => useJobStore((s) => s.jobHistory)
export const useProgressUpdate = () => useJobStore((s) => s.progressUpdate)