import { JobProgressUpdate } from '../schemas/job'

type JobProgressCallback = (update: JobProgressUpdate) => void

export class JobWebSocket {
  private ws: WebSocket | null = null
  private jobId: string
  private callbacks: Set<JobProgressCallback> = new Set()
  private reconnectAttempts = 0
  private maxReconnectAttempts = 5
  private reconnectDelay = 1000
  private shouldReconnect = true

  constructor(jobId: string) {
    this.jobId = jobId
  }

  connect(): Promise<void> {
    return new Promise((resolve, reject) => {
      const wsUrl = `${import.meta.env.VITE_WS_URL || 'ws://localhost:8000'}/api/v1/jobs/${this.jobId}/ws`

      try {
        this.ws = new WebSocket(wsUrl)

        this.ws.onopen = () => {
          console.log(`WebSocket connected for job ${this.jobId}`)
          this.reconnectAttempts = 0
          resolve()
        }

        this.ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data) as JobProgressUpdate
            this.callbacks.forEach((cb) => cb(data))
          } catch (e) {
            console.error('Failed to parse WebSocket message:', e)
          }
        }

        this.ws.onclose = (event) => {
          console.log(`WebSocket closed for job ${this.jobId}:`, event.code, event.reason)
          if (this.shouldReconnect && this.reconnectAttempts < this.maxReconnectAttempts) {
            this.reconnectAttempts++
            const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1)
            console.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts})`)
            setTimeout(() => this.connect(), delay)
          }
        }

        this.ws.onerror = (error) => {
          console.error('WebSocket error:', error)
          if (this.reconnectAttempts === 0) {
            reject(error)
          }
        }
      } catch (e) {
        reject(e)
      }
    })
  }

  disconnect(): void {
    this.shouldReconnect = false
    if (this.ws) {
      this.ws.close(1000, 'Client disconnect')
      this.ws = null
    }
  }

  subscribe(callback: JobProgressCallback): () => void {
    this.callbacks.add(callback)
    return () => this.callbacks.delete(callback)
  }

  get readyState(): number {
    return this.ws?.readyState ?? WebSocket.CLOSED
  }

  get isConnected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN
  }
}

// Singleton manager for multiple job WebSockets
class WebSocketManager {
  private connections: Map<string, JobWebSocket> = new Map()

  getConnection(jobId: string): JobWebSocket {
    let ws = this.connections.get(jobId)
    if (!ws) {
      ws = new JobWebSocket(jobId)
      this.connections.set(jobId, ws)
    }
    return ws
  }

  removeConnection(jobId: string): void {
    const ws = this.connections.get(jobId)
    if (ws) {
      ws.disconnect()
      this.connections.delete(jobId)
    }
  }

  disconnectAll(): void {
    this.connections.forEach((ws) => ws.disconnect())
    this.connections.clear()
  }
}

export const wsManager = new WebSocketManager()