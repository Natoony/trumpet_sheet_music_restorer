import { useRef, useState, useEffect, useCallback } from 'react'
import { Camera, Check, RotateCcw } from 'lucide-react'
import { cn } from '../../lib/utils'
import { Button } from '../ui'

interface CameraInputProps {
  onPhotoCapture: (file: File) => void
  disabled?: boolean
  className?: string
}

export function CameraInput({ onPhotoCapture, disabled = false, className }: CameraInputProps) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [stream, setStream] = useState<MediaStream | null>(null)
  const [isActive, setIsActive] = useState(false)
  const [capturedImage, setCapturedImage] = useState<string | null>(null)
  const [facingMode, setFacingMode] = useState<'environment' | 'user'>('environment')
  const [error, setError] = useState<string | null>(null)

  const startCamera = useCallback(async () => {
    try {
      setError(null)
      const mediaStream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode,
          width: { ideal: 1920 },
          height: { ideal: 1080 },
        },
      })
      setStream(mediaStream)
      if (videoRef.current) {
        videoRef.current.srcObject = mediaStream
        await videoRef.current.play()
      }
      setIsActive(true)
    } catch (err) {
      const error = err instanceof Error ? err.message : 'Failed to access camera'
      setError(error)
      console.error('Camera error:', err)
    }
  }, [facingMode])

  const stopCamera = useCallback(() => {
    if (stream) {
      stream.getTracks().forEach((track) => track.stop())
      setStream(null)
    }
    setIsActive(false)
    setCapturedImage(null)
  }, [stream])

  const capturePhoto = useCallback(() => {
    if (!videoRef.current || !canvasRef.current) return

    const video = videoRef.current
    const canvas = canvasRef.current
    const ctx = canvas.getContext('2d')

    if (!ctx) return

    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    ctx.drawImage(video, 0, 0)

    canvas.toBlob((blob) => {
      if (blob) {
        const file = new File([blob], `camera_photo_${Date.now()}.jpg`, { type: 'image/jpeg' })
        onPhotoCapture(file)
        setCapturedImage(URL.createObjectURL(blob))
      }
    }, 'image/jpeg', 0.95)
  }, [onPhotoCapture])

  const switchCamera = useCallback(() => {
    setFacingMode((prev) => (prev === 'environment' ? 'user' : 'environment'))
  }, [])

  const retakePhoto = useCallback(() => {
    if (capturedImage) {
      URL.revokeObjectURL(capturedImage)
    }
    setCapturedImage(null)
  }, [capturedImage])

  useEffect(() => {
    if (isActive) {
      startCamera()
    } else {
      stopCamera()
    }
    return () => stopCamera()
  }, [isActive, startCamera, stopCamera])

  const toggleCamera = useCallback(() => {
    if (isActive) {
      stopCamera()
    } else {
      startCamera()
    }
  }, [isActive, startCamera, stopCamera])

  return (
    <div className={cn('relative', className)}>
      {error && (
        <div className="mb-4 p-4 bg-error border border-error-border rounded-xl text-error-text text-sm flex items-center gap-2">
          <span>{error}</span>
          <Button variant="ghost" size="sm" onClick={startCamera}>Retry</Button>
        </div>
      )}

      <div className="relative rounded-2xl overflow-hidden bg-ink aspect-video">
        {capturedImage ? (
          <>
            <img
              src={capturedImage}
              alt="Captured photo"
              className="w-full h-full object-cover"
            />
            <div className="absolute inset-0 flex items-center justify-center gap-4 p-4 bg-ink/50">
              <Button variant="secondary" size="lg" onClick={retakePhoto}>
                <RotateCcw className="w-5 h-5" />
                <span>Retake</span>
              </Button>
              <Button variant="primary" size="lg" onClick={() => {
                fetch(capturedImage)
                  .then(res => res.blob())
                  .then(blob => {
                    const file = new File([blob], `camera_photo_${Date.now()}.jpg`, { type: 'image/jpeg' })
                    onPhotoCapture(file)
                  })
              }}>
                <Check className="w-5 h-5" />
                <span>Use Photo</span>
              </Button>
            </div>
          </>
        ) : (
          <>
            <video
              ref={videoRef}
              className="w-full h-full object-cover"
              playsInline
              muted
            />
            <canvas ref={canvasRef} className="hidden" />
            {!isActive && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 text-paper-2 p-4">
                <Camera className="w-12 h-12 opacity-50" />
                <p className="text-lg font-medium">Camera is off</p>
                <Button variant="primary" size="lg" onClick={toggleCamera}>
                  <Camera className="w-5 h-5" />
                  <span>Turn On Camera</span>
                </Button>
              </div>
            )}
            {isActive && (
              <div className="absolute bottom-4 left-4 right-4 flex items-center justify-between">
                <Button variant="ghost" size="sm" onClick={switchCamera} className="glass">
                  <RotateCcw className="w-5 h-5" />
                </Button>
                <Button variant="primary" size="xl" onClick={capturePhoto} className="w-20 h-20 rounded-full p-0 shadow-brass">
                  <span className="w-10 h-10 rounded-full bg-white/20 border-4 border-white" />
                </Button>
                <div className="w-20" />
              </div>
            )}
          </>
        )}
      </div>

      {!isActive && !capturedImage && (
        <div className="mt-4 text-center">
          <Button variant="primary" onClick={toggleCamera} disabled={disabled}>
            <Camera className="w-5 h-5" />
            <span>Open Camera</span>
          </Button>
        </div>
      )}
    </div>
  )
}