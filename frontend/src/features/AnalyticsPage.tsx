import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, API, query } from '../api/client'
import { useSession } from '../api/session'
import type { Summary, Totals } from '../api/types'
import { Button, DownloadLink, Empty, ErrorNote, Skeletons } from '../components/ui'
import { addDays, dayKey, formatMinutes } from '../lib/time'

const WEEKDAYS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']

const shortDay = (day: string) =>
  new Intl.DateTimeFormat('es-CL', { timeZone: 'UTC', day: 'numeric', month: 'short' }).format(
    new Date(`${day}T12:00:00Z`),
  )

function Panel({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="min-w-0 rounded-lg border border-line bg-panel p-4">
      <h2 className="font-semibold">{title}</h2>
      {note && <p className="text-muted">{note}</p>}
      <div className="mt-3 overflow-x-auto">{children}</div>
    </section>
  )
}

function Comparison({ summary }: { summary: Summary }) {
  const rows: { label: string; key: keyof Totals; time?: boolean }[] = [
    { label: 'Incidentes reportados', key: 'reported' },
    { label: 'Resueltos', key: 'resolved' },
    { label: 'Siguen abiertos', key: 'open' },
    { label: 'Hasta asignar unidad', key: 'minutes_to_assign', time: true },
    { label: 'Hasta llegar al lugar', key: 'minutes_to_attend', time: true },
    { label: 'Hasta cerrar', key: 'minutes_to_close', time: true },
  ]
  return (
    <table className="grid-table">
      <thead>
        <tr>
          <th className="static!">Indicador</th>
          <th className="static! text-right!">Este periodo</th>
          <th className="static! text-right!">Periodo anterior</th>
          <th className="static! text-right!">Cambio</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ label, key, time }) => {
          const current = summary.current[key]
          const previous = summary.previous[key]
          const change =
            current !== null && previous ? Math.round((current / previous - 1) * 100) : null
          const show = (value: number | null) =>
            time ? formatMinutes(value) : (value ?? 0).toLocaleString('es-CL')
          return (
            <tr key={key}>
              <td>{label}</td>
              <td className="text-right font-semibold">{show(current)}</td>
              <td className="text-right text-muted">{show(previous)}</td>
              <td className="text-right">
                {change === null
                  ? 'Sin base'
                  : change === 0
                    ? 'Igual'
                    : `${Math.abs(change)} % ${change > 0 ? 'más' : 'menos'}`}
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

function Bars({ rows }: { rows: { name: string; total: number }[] }) {
  const max = Math.max(1, ...rows.map((row) => row.total))
  const sum = rows.reduce((total, row) => total + row.total, 0)
  return (
    <ul className="space-y-2">
      {rows.map((row) => (
        <li
          key={row.name}
          title={`${row.name}: ${row.total} incidentes, ${Math.round((row.total / sum) * 100)} % del total`}
          className="grid grid-cols-[10rem_1fr_3rem] max-md:grid-cols-[8rem_1fr_3rem] items-center gap-3"
        >
          <span className="truncate">{row.name}</span>
          <span className="h-3.5">
            <span
              className="block h-full rounded-r-[4px]"
              style={{ width: `${(row.total / max) * 100}%`, background: 'var(--series-1)' }}
            />
          </span>
          <span className="text-right">{row.total.toLocaleString('es-CL')}</span>
        </li>
      ))}
    </ul>
  )
}

function HourGrid({ cells }: { cells: Summary['by_hour'] }) {
  const max = Math.max(1, ...cells.map((cell) => cell.total))
  const lookup = new Map(cells.map((cell) => [`${cell.weekday}-${cell.hour}`, cell.total]))
  return (
    <table className="w-full min-w-[640px] table-fixed border-separate border-spacing-0.5 text-center text-[13px]">
      <thead>
        <tr>
          <th className="w-20 text-left font-normal text-muted">Hora</th>
          {Array.from({ length: 24 }, (_, hour) => (
            <th key={hour} className="font-normal text-muted">
              {hour}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {WEEKDAYS.map((name, index) => (
          <tr key={name}>
            <th className="text-left font-normal text-muted">{name}</th>
            {Array.from({ length: 24 }, (_, hour) => {
              const total = lookup.get(`${index + 1}-${hour}`) ?? 0
              return (
                <td
                  key={hour}
                  title={`${name} a las ${hour}:00, ${total} incidentes`}
                  className="h-7 rounded-xs"
                  style={{
                    background: total
                      ? `rgb(var(--heat) / ${0.12 + (total / max) * 0.48})`
                      : 'var(--raised)',
                  }}
                >
                  {total || ''}
                </td>
              )
            })}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function AnalyticsPage() {
  const { timeZone } = useSession()
  const today = dayKey(new Date(), timeZone)
  const [range, setRange] = useState({ from: addDays(today, -29), to: today })
  const summary = useQuery({
    queryKey: ['analytics', range],
    queryFn: () =>
      api<Summary>('/analytics/summary', { params: { date_from: range.from, date_to: range.to } }),
    placeholderData: (previous) => previous,
    enabled: !!range.from && !!range.to,
  })
  const data = summary.data
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-7xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold">Estadísticas</h1>
          {[7, 30, 90].map((days) => {
            const from = addDays(today, 1 - days)
            const active = range.from === from && range.to === today
            return (
              <Button
                key={days}
                aria-pressed={active}
                className={active ? 'border-accent! bg-accent-soft! text-accent' : ''}
                onClick={() => setRange({ from, to: today })}
              >
                {days} días
              </Button>
            )
          })}
          <label className="flex items-center gap-1.5 text-muted">
            Desde
            <input
              className="field w-auto"
              type="date"
              value={range.from}
              max={range.to}
              onChange={(event) => setRange({ ...range, from: event.target.value })}
            />
          </label>
          <label className="flex items-center gap-1.5 text-muted">
            Hasta
            <input
              className="field w-auto"
              type="date"
              value={range.to}
              min={range.from}
              max={today}
              onChange={(event) => setRange({ ...range, to: event.target.value })}
            />
          </label>
          {data && !summary.isError && (
            <DownloadLink
              href={`${API}/analytics/report.pdf${query({ date_from: data.date_from, date_to: data.date_to })}`}
              label="Descargar PDF"
            />
          )}
        </div>
        <ErrorNote error={summary.error} onRetry={() => void summary.refetch()} />
        {summary.isPending && <Skeletons rows={5} className="h-32" />}
        {data && data.current.reported === 0 && (
          <Empty title="Sin incidentes en este periodo">Elige un rango de fechas más amplio.</Empty>
        )}
        {data && data.current.reported > 0 && (
          <div
            className={`grid gap-4 lg:grid-cols-2 ${summary.isPlaceholderData ? 'opacity-60' : ''}`}
          >
            <Panel
              title="Comparación con el periodo anterior"
              note="Los tiempos son medianas: la mitad de los incidentes tardó menos."
            >
              <Comparison summary={data} />
            </Panel>
            <Panel
              title="Incidentes por día"
              note="Resueltos cuenta, de los reportados cada día, los que ya se resolvieron."
            >
              <div className="mb-2 flex gap-4" aria-hidden>
                {[
                  ['Reportados', '--series-1'],
                  ['Resueltos', '--series-2'],
                ].map(([label, color]) => (
                  <span key={label} className="flex items-center gap-1.5">
                    <span className="h-0.5 w-4" style={{ background: `var(${color})` }} />
                    {label}
                  </span>
                ))}
              </div>
              <div
                className="h-60"
                role="img"
                aria-label={`Incidentes por día del ${shortDay(data.date_from)} al ${shortDay(data.date_to)}`}
              >
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.by_day} margin={{ top: 4, right: 8, bottom: 0, left: -22 }}>
                    <CartesianGrid vertical={false} stroke="var(--line)" />
                    <XAxis
                      dataKey="day"
                      tickFormatter={shortDay}
                      minTickGap={40}
                      tickLine={false}
                      stroke="var(--line-strong)"
                      tick={{ fill: 'var(--muted)', fontSize: 13 }}
                    />
                    <YAxis
                      allowDecimals={false}
                      tickLine={false}
                      axisLine={false}
                      tick={{ fill: 'var(--muted)', fontSize: 13 }}
                    />
                    <Tooltip
                      labelFormatter={(value) => shortDay(String(value))}
                      contentStyle={{
                        background: 'var(--panel)',
                        border: '1px solid var(--line-strong)',
                        borderRadius: 4,
                      }}
                      itemStyle={{ color: 'var(--ink)' }}
                      cursor={{ stroke: 'var(--line-strong)' }}
                    />
                    {(
                      [
                        ['reported', 'Reportados', 1],
                        ['resolved', 'Resueltos', 2],
                      ] as const
                    ).map(([key, name, slot]) => (
                      <Line
                        key={key}
                        dataKey={key}
                        name={name}
                        stroke={`var(--series-${slot})`}
                        strokeWidth={2}
                        dot={false}
                        activeDot={{ r: 4, stroke: 'var(--panel)', strokeWidth: 2 }}
                        isAnimationActive={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Panel>
            <Panel title="Por categoría">
              <Bars rows={data.by_category} />
            </Panel>
            <Panel title="Por sector">
              <Bars rows={data.by_sector} />
            </Panel>
            <div className="min-w-0 lg:col-span-2">
              <Panel
                title="Carga por día y hora"
                note="Cantidad de incidentes según la hora del reporte."
              >
                <HourGrid cells={data.by_hour} />
              </Panel>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
