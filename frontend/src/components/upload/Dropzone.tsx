import { useCallback, useRef, useState, DragEvent, ChangeEvent } from 'react'
import { FileText, Image, Music, X } from 'lucide-react'
import { cn, formatFileSize } from '../../lib/utils'

interface DropzoneProps {
  onFilesSelect: (files: File[]) => void
  accept?: string
  maxFiles?: number
  maxSizeMB?: number
  multiple?: boolean
  disabled?: boolean
  className?: string
}

const ACCEPTED_TYPES = {
  image: ['image/png', 'image/jpeg', 'image/tiff', 'image/bmp', 'application/pdf'],
  audio: ['audio/mpeg', 'audio/wav', 'audio/flac', 'audio/ogg', 'audio/mp4', 'audio/webm'],
}

export function Dropzone({
  onFilesSelect,
  accept = 'image',
  maxFiles = 1,
  maxSizeMB = 100,
  multiple = false,
  disabled = false,
  className,
}: DropzoneProps) {
  const [isDragActive, setIsDragActive] = useState(false)
  const [selectedFiles, setSelectedFiles] = useState<File[]>([])
  const fileInputRef = useRef<HTMLInputElement>(null)

  const acceptedTypes = ACCEPTED_TYPES[accept as keyof typeof ACCEPTED_TYPES] || ACCEPTED_TYPES.image
  const acceptString = acceptedTypes.join(',')

  const validateFile = useCallback((file: File): string | null => {
    if (!acceptedTypes.includes(file.type)) {
      return `File type "${file.type}" is not supported. Accepted: ${acceptedTypes.join(', ')}`
    }
    if (file.size > maxSizeMB * 1024 * 1024) {
      return `File size exceeds ${maxSizeMB}MB limit`
    }
    return null
  }, [acceptedTypes, maxSizeMB])

  const handleFiles = useCallback((files: FileList | File[]) => {
    const fileArray = Array.from(files)
    const errors: string[] = []
    const validFiles: File[] = []

    for (const file of fileArray) {
      const error = validateFile(file)
      if (error) {
        errors.push(`${file.name}: ${error}`)
      } else {
        validFiles.push(file)
      }
    }

    if (validFiles.length > maxFiles) {
      errors.push(`Maximum ${maxFiles} file(s) allowed`)
      validFiles.splice(maxFiles)
    }

    if (errors.length > 0) {
      alert(errors.join('\n'))
    }

    if (validFiles.length > 0) {
      setSelectedFiles((prev) => [...prev, ...validFiles].slice(0, maxFiles))
      onFilesSelect(validFiles)
    }
  }, [validateFile, maxFiles, onFilesSelect])

  const handleDrag = useCallback((e: DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setIsDragActive(true)
    } else if (e.type === 'dragleave') {
      setIsDragActive(false)
    }
  }, [])

  const handleDrop = useCallback((e: DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragActive(false)

    if (e.dataTransfer.files.length > 0) {
      handleFiles(e.dataTransfer.files)
    }
  }, [handleFiles])

  const handleClick = useCallback(() => {
    if (!disabled) {
      fileInputRef.current?.click()
    }
  }, [disabled])

  const handleFileChange = useCallback((e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      handleFiles(e.target.files)
    }
    e.target.value = ''
  }, [handleFiles])

  const removeFile = useCallback((index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index))
  }, [])

  return (
    <div
      className={cn('dropzone relative', isDragActive && 'active', disabled && 'opacity-50 cursor-not-allowed', className)}
      onDragEnter={handleDrag}
      onDragLeave={handleDrag}
      onDragOver={handleDrag}
      onDrop={handleDrop}
      onClick={handleClick}
      role="button"
      tabIndex={disabled ? -1 : 0}
      onKeyDown={(e) => {
        if ((e.key === 'Enter' || e.key === ' ') && !disabled) {
          e.preventDefault()
          handleClick()
        }
      }}
    >
      <input
        ref={fileInputRef}
        type="file"
        accept={acceptString}
        multiple={multiple}
        disabled={disabled}
        onChange={handleFileChange}
        className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
        aria-label="Choose files"
      />

      <div className="text-center py-8">
        <div className="mx-auto w-16 h-16 rounded-2xl bg-line/50 flex items-center justify-center mb-4">
          {accept === 'audio' ? (
            <Music className="w-8 h-8 text-ink-soft" />
          ) : (
            <Image className="w-8 h-8 text-ink-soft" />
          )}
        </div>

        <p className="font-semibold text-lg text-ink mb-1">
          {isDragActive ? 'Drop files here' : 'Drag & drop files here'}
        </p>

        <p className="text-ink-soft text-sm mb-4">
          or click to browse
        </p>

        <p className="text-xs text-ink-soft/60 mb-4">
          {accept === 'audio'
            ? 'MP3, WAV, FLAC, OGG, M4A (max 100MB)'
            : 'PNG, JPG, TIFF, BMP, PDF (max 100MB)'}
        </p>

        {selectedFiles.length > 0 && (
          <div className="space-y-2 mt-4 max-h-48 overflow-y-auto">
            {selectedFiles.map((file, index) => (
              <div key={index} className="flex items-center gap-3 p-3 bg-paper-2 rounded-xl border border-line">
                <div className="w-10 h-10 rounded-lg bg-sage flex items-center justify-center flex-shrink-0">
                  {file.type.startsWith('audio') ? (
                    <Music className="w-5 h-5 text-[#24382E]" />
                  ) : file.type === 'application/pdf' ? (
                    <FileText className="w-5 h-5 text-[#24382E]" />
                  ) : (
                    <Image className="w-5 h-5 text-[#24382E]" />
                  )}
                </div>
                <div className="flex-1 min-w-0 text-left">
                  <p className="font-medium text-ink truncate">{file.name}</p>
                  <p className="text-xs text-ink-soft">{formatFileSize(file.size)}</p>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    removeFile(index)
                  }}
                  className="text-ink-soft hover:text-error-text transition-colors p-1"
                  aria-label={`Remove ${file.name}`}
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}