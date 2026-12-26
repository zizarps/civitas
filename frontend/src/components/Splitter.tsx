import { useState, type CSSProperties } from 'react'

/** Width of a side panel, dragged or moved with the arrow keys, remembered per browser. */
export function usePanelWidth(key: string, initial: number, min: number, max: number) {
  const storage = `civitas-width-${key}`
  const [width, setWidth] = useState(() => {
    const saved = Number(localStorage.getItem(storage))
    return saved >= min && saved <= max ? saved : initial
  })
  const update = (value: number) => {
    const next = Math.round(Math.min(max, Math.max(min, value)))
    setWidth(next)
    localStorage.setItem(storage, String(next))
  }
  return { width, update, min, max, style: { width } satisfies CSSProperties }
}

export function Splitter({
  label,
  panel,
  side,
  from = 'lg',
}: {
  label: string
  panel: ReturnType<typeof usePanelWidth>
  side: 'left' | 'right'
  /** Screen size where the panel stops having a fixed width. */
  from?: 'lg' | 'xl'
}) {
  const sign = side === 'left' ? 1 : -1
  return (
    <div
      role="separator"
      tabIndex={0}
      aria-label={label}
      aria-orientation="vertical"
      aria-valuenow={panel.width}
      aria-valuemin={panel.min}
      aria-valuemax={panel.max}
      className={`relative z-10 hidden w-px shrink-0 cursor-col-resize touch-none bg-line before:absolute before:inset-y-0 before:-left-1 before:w-2.5 hover:bg-accent focus-visible:bg-accent ${from === 'xl' ? 'xl:block' : 'lg:block'}`}
      onKeyDown={(event) => {
        if (event.key === 'ArrowLeft') panel.update(panel.width - 16 * sign)
        if (event.key === 'ArrowRight') panel.update(panel.width + 16 * sign)
      }}
      onPointerDown={(event) => {
        const start = event.clientX
        const initial = panel.width
        const target = event.currentTarget
        target.setPointerCapture(event.pointerId)
        target.onpointermove = (move) => panel.update(initial + (move.clientX - start) * sign)
        target.onpointerup = () => {
          target.onpointermove = null
          target.onpointerup = null
        }
      }}
    />
  )
}
