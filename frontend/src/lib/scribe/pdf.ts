import { layoutScore, svg } from './render.js'
import type { ScoreEvent, ScoreSettings } from './types'

const MARGIN = 45
const TITLE_HEIGHT = 60
const DRAWN_WIDTH = 760 // drawing units across a line, which sets how large the notes print

interface System {
  top: number
  bottom: number
  markup: string
}

/** Splits the lines of music into pages, never through a line. */
export function paginate(systems: System[], firstPage: number, otherPages: number): System[][] {
  const pages: System[][] = [[]]
  let used = 0
  for (const system of systems) {
    const height = system.bottom - system.top
    const room = pages.length === 1 ? firstPage : otherPages
    if (used + height > room && pages[pages.length - 1].length) {
      pages.push([])
      used = 0
    }
    pages[pages.length - 1].push(system)
    used += height
  }
  return pages
}

export async function scorePdf(events: ScoreEvent[], settings: ScoreSettings): Promise<Blob> {
  const [{ jsPDF }, { svg2pdf }] = await Promise.all([import('jspdf'), import('svg2pdf.js')])
  const doc = new jsPDF({ unit: 'pt', format: 'a4' })
  const page = { width: doc.internal.pageSize.getWidth(), height: doc.internal.pageSize.getHeight() }
  const usable = { width: page.width - 2 * MARGIN, height: page.height - 2 * MARGIN }

  const score = layoutScore(events, { ...settings, width: DRAWN_WIDTH })
  const scale = usable.width / score.width
  const pages = paginate(score.systems, (usable.height - TITLE_HEIGHT) / scale, usable.height / scale)

  doc.setProperties({ title: settings.title })
  drawTitle(doc, settings.title, page.width)

  for (const [index, systems] of pages.entries()) {
    if (index) doc.addPage()
    const top = systems[0].top
    const height = systems[systems.length - 1].bottom - top
    const markup = `<g transform="translate(0 ${-top})">${systems.map((s) => s.markup).join('')}</g>`
    const holder = document.createElement('div')
    holder.innerHTML = svg(score.width, height, markup, '').replaceAll('currentColor', '#000')
    // svg2pdf measures text, which only works on elements that are in the page.
    holder.style.cssText = 'position:absolute;left:-9999px;width:800px'
    document.body.append(holder)
    try {
      await svg2pdf(holder.firstElementChild!, doc, {
        x: MARGIN,
        y: MARGIN + (index ? 0 : TITLE_HEIGHT),
        width: usable.width,
        height: height * scale,
      })
    } finally {
      holder.remove()
    }
    if (pages.length > 1) {
      doc.setFont('times', 'normal').setFontSize(10)
      doc.text(String(index + 1), page.width / 2, page.height - 24, { align: 'center' })
    }
  }
  return doc.output('blob')
}

type Pdf = InstanceType<typeof import('jspdf').jsPDF>

/** The fonts built into PDF only cover Western European letters, so other titles go in as a picture. */
function drawTitle(doc: Pdf, title: string, pageWidth: number) {
  if (/^[\x20-\xff]*$/.test(title)) {
    doc.setFont('times', 'normal').setFontSize(22)
    doc.text(title, pageWidth / 2, MARGIN + 16, { align: 'center', maxWidth: pageWidth - 2 * MARGIN })
    return
  }
  const canvas = document.createElement('canvas')
  const width = pageWidth - 2 * MARGIN
  canvas.width = width * 4
  canvas.height = 30 * 4
  const pen = canvas.getContext('2d')!
  pen.scale(4, 4)
  pen.font = '22px Georgia, serif'
  pen.textAlign = 'center'
  pen.fillText(title, width / 2, 22, width)
  doc.addImage(canvas.toDataURL('image/png'), 'PNG', MARGIN, MARGIN - 6, width, 30)
}
