import { useEffect, useRef, useState } from 'react'
// The legacy build also runs on iOS 16.
import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs'
import workerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'
import { Notice } from './Notice'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

/** Shows every page of a PDF, sharp on high-density screens. */
export function PdfPages({ file, title }: { file: Blob; title: string }) {
  const box = useRef<HTMLDivElement>(null)
  const [failed, setFailed] = useState(false)
  const [drawn, setDrawn] = useState(false)

  useEffect(() => {
    let current = true
    const holder = box.current!
    let task: pdfjs.PDFDocumentLoadingTask | undefined

    const draw = async () => {
      task = pdfjs.getDocument({ data: await file.arrayBuffer() })
      const doc = await task.promise
      const pages: HTMLCanvasElement[] = []
      for (let number = 1; number <= doc.numPages; number++) {
        const page = await doc.getPage(number)
        const density = Math.min(window.devicePixelRatio || 1, 3)
        const viewport = page.getViewport({ scale: (holder.clientWidth * density) / page.getViewport({ scale: 1 }).width })
        const canvas = document.createElement('canvas')
        canvas.width = viewport.width
        canvas.height = viewport.height
        canvas.className = 'sheet block w-full'
        canvas.setAttribute('role', 'img')
        canvas.setAttribute('aria-label', `${title}, page ${number} of ${doc.numPages}`)
        await page.render({ canvasContext: canvas.getContext('2d')!, viewport }).promise
        pages.push(canvas)
      }
      if (!current) return
      holder.replaceChildren(...pages)
      setDrawn(true)
    }
    draw().catch(() => current && setFailed(true))
    return () => {
      current = false
      void task?.destroy()
    }
  }, [file, title])

  return (
    <>
      {failed && <Notice>The preview could not be drawn. You can still save the PDF.</Notice>}
      {!drawn && !failed && <p className="text-ink-soft">Drawing the pages…</p>}
      <div ref={box} className="space-y-6" />
    </>
  )
}
