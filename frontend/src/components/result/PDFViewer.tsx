import { useEffect, useRef, useState, useCallback } from 'react'
import { Download, ZoomIn, ZoomOut, RotateCw, Fullscreen, Minimize, ChevronLeft, ChevronRight } from 'lucide-react'
import { cn } from '../../lib/utils'
import { Button } from '../ui'
import * as pdfjsLib from 'pdfjs-dist'

// Set worker src
pdfjsLib.GlobalWorkerOptions.workerSrc = `https://unpkg.com/pdfjs-dist@${pdfjsLib.version}/build/pdf.worker.min.mjs`

interface PDFViewerProps {
  url: string
  fileName?: string
  className?: string
  initialScale?: number
}

export function PDFViewer({ url, fileName, className, initialScale = 1.0 }: PDFViewerProps) {
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null)
  const [currentPage, setCurrentPage] = useState(1)
  const [numPages, setNumPages] = useState(0)
  const [scale, setScale] = useState(initialScale)
  const [rotation, setRotation] = useState(0)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)

  // Load PDF document
  useEffect(() => {
    let cancelled = false

    const loadPdf = async () => {
      try {
        setIsLoading(true)
        setError(null)
        const loadingTask = pdfjsLib.getDocument({ url })
        const doc = await loadingTask.promise

        if (!cancelled) {
          setPdfDoc(doc)
          setNumPages(doc.numPages)
          setCurrentPage(1)
        }
      } catch (err) {
        if (!cancelled) {
          setError('Failed to load PDF')
          console.error('PDF load error:', err)
        }
      } finally {
        if (!cancelled) setIsLoading(false)
      }
    }

    loadPdf()
    return () => {
      cancelled = true
    }
  }, [url])

  // Render page
  const renderPage = useCallback(async (pageNum: number) => {
    if (!pdfDoc || !canvasRef.current) return

    try {
      const page = await pdfDoc.getPage(pageNum)
      const viewport = page.getViewport({ scale, rotation })

      const canvas = canvasRef.current
      const context = canvas.getContext('2d')
      if (!context) return

      canvas.width = viewport.width
      canvas.height = viewport.height

      const renderContext = {
        canvasContext: context,
        viewport,
      }

      await page.render(renderContext).promise
    } catch (err) {
      console.error('Page render error:', err)
    }
  }, [pdfDoc, scale, rotation])

  // Render when page/scale/rotation changes
  useEffect(() => {
    renderPage(currentPage)
  }, [currentPage, renderPage])

  const handleZoomIn = () => setScale((s) => Math.min(s * 1.2, 3))
  const handleZoomOut = () => setScale((s) => Math.max(s / 1.2, 0.5))
  const handleRotate = () => setRotation((r) => (r + 90) % 360)
  const handlePrevPage = () => setCurrentPage((p) => Math.max(p - 1, 1))
  const handleNextPage = () => setCurrentPage((p) => Math.min(p + 1, numPages))

  const handleDownload = () => {
    const a = document.createElement('a')
    a.href = url
    a.download = fileName || 'score.pdf'
    a.target = '_blank'
    a.click()
  }

  const handleFullscreen = () => {
    if (containerRef.current) {
      if (!document.fullscreenElement) {
        containerRef.current.requestFullscreen()
      } else {
        document.exitFullscreen()
      }
    }
  }

  if (error) {
    return (
      <div className={cn('card p-8 text-center', className)}>
        <p className="text-error-text mb-4">{error}</p>
        <Button variant="secondary" onClick={handleDownload}>
          <Download className="w-4 h-4" />
          Download PDF instead
        </Button>
      </div>
    )
  }

  return (
    <div ref={containerRef} className={cn('card overflow-hidden', className)}>
      {/* Toolbar */}
      <div className="card-header flex flex-wrap items-center gap-2 bg-paper-2/50">
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={handlePrevPage} disabled={currentPage === 1}>
            <ChevronLeft className="w-4 h-4" />
          </Button>
          <span className="font-mono text-ink px-2">
            Page {currentPage} / {numPages}
          </span>
          <Button variant="ghost" size="sm" onClick={handleNextPage} disabled={currentPage === numPages}>
            <ChevronRight className="w-4 h-4" />
          </Button>
        </div>

        <div className="w-px h-6 bg-line mx-2" />

        <div className="flex items-center gap-1">
          <Button variant="ghost" size="sm" onClick={handleZoomOut} title="Zoom out">
            <ZoomOut className="w-4 h-4" />
          </Button>
          <span className="text-sm font-mono text-ink w-16 text-center">
            {Math.round(scale * 100)}%
          </span>
          <Button variant="ghost" size="sm" onClick={handleZoomIn} title="Zoom in">
            <ZoomIn className="w-4 h-4" />
          </Button>
        </div>

        <div className="w-px h-6 bg-line mx-2" />

        <Button variant="ghost" size="sm" onClick={handleRotate} title="Rotate">
          <RotateCw className="w-4 h-4" />
        </Button>

        <div className="flex-1" />

        <Button variant="ghost" size="sm" onClick={handleDownload}>
          <Download className="w-4 h-4" />
          <span className="hidden sm:inline">Download</span>
        </Button>

        <Button variant="ghost" size="sm" onClick={handleFullscreen}>
          {document.fullscreenElement ? <Minimize className="w-4 h-4" /> : <Fullscreen className="w-4 h-4" />}
        </Button>
      </div>

      {/* Canvas */}
      <div className="p-4 bg-ink/5 flex items-center justify-center min-h-[400px]">
        {isLoading ? (
          <div className="text-center text-ink-soft">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-brass mx-auto mb-2" />
            <p>Loading score...</p>
          </div>
        ) : (
          <div className="relative shadow-elevated bg-white">
            <canvas
              ref={canvasRef}
              className="result-image max-w-full max-h-[70vh]"
              style={{ transform: `rotate(${rotation}deg)` }}
            />
          </div>
        )}
      </div>
    </div>
  )
}