import type { Map as MapLibre } from 'maplibre-gl'
import type { Priority } from '../api/types'
import { PRIORITY_SHAPES } from '../components/marks'

const RATIO = 2
const FONT = '"Atkinson Hyperlegible Next Variable", system-ui, sans-serif'
const PRIORITY_BY_RANK: Priority[] = ['critical', 'high', 'medium', 'low']

function css(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

function canvas(width: number, height: number) {
  const element = document.createElement('canvas')
  element.width = Math.ceil(width) * RATIO
  element.height = Math.ceil(height) * RATIO
  const context = element.getContext('2d')
  if (!context) throw new Error('Canvas 2D is not available')
  context.scale(RATIO, RATIO)
  context.textAlign = 'center'
  context.textBaseline = 'middle'
  return context
}

function textWidth(text: string, font: string): number {
  const context = canvas(1, 1)
  context.font = font
  return context.measureText(text).width
}

function drawIncident(priority: Priority, selected: boolean) {
  const size = selected ? 34 : 24
  const context = canvas(size, size)
  const scale = (selected ? 22 : 16) / 16
  context.translate((size - 16 * scale) / 2, (size - 16 * scale) / 2)
  context.scale(scale, scale)
  const path = new Path2D(PRIORITY_SHAPES[priority])
  context.lineJoin = 'round'
  context.strokeStyle = css(selected ? '--ink' : '--panel')
  context.lineWidth = selected ? 5 : 3.5
  context.stroke(path)
  context.fillStyle = css(`--mark-${priority}`)
  context.fill(path)
  return context
}

function drawCluster(count: string, rank: number) {
  const size = 28 + Math.min(14, count.length * 5)
  const context = canvas(size, size)
  context.beginPath()
  context.arc(size / 2, size / 2, size / 2 - 3, 0, Math.PI * 2)
  context.fillStyle = css('--panel')
  context.fill()
  context.lineWidth = 3
  context.strokeStyle = css(`--mark-${PRIORITY_BY_RANK[rank] ?? 'low'}`)
  context.stroke()
  context.fillStyle = css('--ink')
  context.font = `600 13px ${FONT}`
  context.fillText(count, size / 2, size / 2 + 0.5)
  return context
}

function drawUnit(code: string, status: string) {
  const font = `600 11px ${FONT}`
  const width = textWidth(code, font) + 12
  const context = canvas(width + 4, 24)
  const busy = status !== 'available'
  context.beginPath()
  context.roundRect(2, 2, width, 17, 3)
  context.fillStyle = css(busy ? '--accent' : '--panel')
  context.fill()
  context.lineWidth = 1.5
  context.strokeStyle = css(busy ? '--panel' : '--accent')
  context.stroke()
  context.fillStyle = css(busy ? '--accent-ink' : '--ink')
  context.font = font
  context.fillText(code, 2 + width / 2, 11)
  return context
}

function drawLabel(text: string, style: string) {
  const strong = style === 'strong'
  const size = strong ? 13 : style === 'street' ? 11 : 12
  const font = `${strong ? 600 : 500} ${size}px ${FONT}`
  const context = canvas(textWidth(text, font) + 10, 20)
  context.font = font
  context.lineJoin = 'round'
  context.lineWidth = 4
  context.strokeStyle = css('--panel')
  const x = context.canvas.width / RATIO / 2
  context.strokeText(text, x, 10)
  context.fillStyle = css(strong ? '--ink' : '--muted')
  context.fillText(text, x, 10)
  return context
}

/** Every symbol is drawn on demand, so the map needs no sprite and no font server. */
export function installImages(map: MapLibre) {
  map.setMissingStyleImageResolver((id) => {
    if (!id.startsWith('civitas|') || map.hasImage(id)) return
    const [, kind, first = '', second = ''] = id.split('|')
    const context =
      kind === 'incident'
        ? drawIncident(first as Priority, second === 'selected')
        : kind === 'cluster'
          ? drawCluster(first, Number(second))
          : kind === 'unit'
            ? drawUnit(first, second)
            : drawLabel(first, kind === 'street' ? kind : second)
    const { width, height } = context.canvas
    map.addImage(id, context.getImageData(0, 0, width, height), { pixelRatio: RATIO })
  })
}
