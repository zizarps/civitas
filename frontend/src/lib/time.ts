/** Dates are always shown in the organization's time zone, not the browser's. */

export function formatDateTime(iso: string, timeZone: string): string {
  return new Intl.DateTimeFormat('es-CL', {
    timeZone,
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(iso))
}

export function formatTime(iso: string | Date, timeZone: string): string {
  return new Intl.DateTimeFormat('es-CL', {
    timeZone,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(iso))
}

export function elapsed(iso: string, now: number): string {
  const minutes = Math.max(0, Math.floor((now - Date.parse(iso)) / 60_000))
  if (minutes < 1) return 'ahora'
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} h ${String(minutes % 60).padStart(2, '0')}`
  return `${Math.floor(hours / 24)} d`
}

export function ago(iso: string, now: number): string {
  const time = elapsed(iso, now)
  return time === 'ahora' ? 'recién' : `hace ${time}`
}

export function formatMinutes(value: number | null): string {
  if (value === null) return 'Sin datos'
  if (value < 60) return `${value.toLocaleString('es-CL', { maximumFractionDigits: 1 })} min`
  return `${Math.floor(value / 60)} h ${Math.round(value % 60)} min`
}

function offsetMinutes(at: Date, timeZone: string): number {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-US', {
      timeZone,
      hourCycle: 'h23',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    })
      .formatToParts(at)
      .map((part) => [part.type, Number(part.value)]),
  )
  const wall = Date.UTC(
    parts.year ?? 0,
    (parts.month ?? 1) - 1,
    parts.day,
    parts.hour,
    parts.minute,
  )
  return Math.round((wall - at.getTime()) / 60_000)
}

/** '2026-01-31' in the given zone. */
export function dayKey(at: Date | string, timeZone: string): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone }).format(new Date(at))
}

/** Interprets a wall-clock 'YYYY-MM-DDTHH:mm' in the given zone. */
export function zonedToUtc(local: string, timeZone: string): Date {
  const guess = new Date(`${local}:00Z`)
  const first = new Date(guess.getTime() - offsetMinutes(guess, timeZone) * 60_000)
  // Repeating the step settles hours next to a daylight saving change.
  return new Date(guess.getTime() - offsetMinutes(first, timeZone) * 60_000)
}

export function toLocalInput(iso: string | Date, timeZone: string): string {
  return `${dayKey(iso, timeZone)}T${formatTime(iso, timeZone)}`
}

/** A calendar day, 'YYYY-MM-DD', which has no time zone. */
export function formatDay(day: string): string {
  return new Intl.DateTimeFormat('es-CL', {
    timeZone: 'UTC',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(new Date(`${day}T12:00:00Z`))
}

export function addDays(day: string, amount: number): string {
  const date = new Date(`${day}T12:00:00Z`)
  date.setUTCDate(date.getUTCDate() + amount)
  return date.toISOString().slice(0, 10)
}

export function mondayOf(day: string): string {
  const weekday = new Date(`${day}T12:00:00Z`).getUTCDay()
  return addDays(day, -((weekday + 6) % 7))
}
