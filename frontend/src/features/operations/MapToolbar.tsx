import { Layers, Ruler, Search } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import type { Category } from '../../api/types'
import { IconButton } from '../../components/ui'
import { distanceMetres, formatDistance, type LngLat } from '../../lib/geo'
import { usePreferences } from '../../stores'
import { usePlaceSearch } from '../incidents/queries'

const RESULT_KIND = { incident: 'Incidente', poi: 'Lugar', sector: 'Sector' }

function PlaceSearch({ onGo }: { onGo: (position: LngLat, incidentId: string | null) => void }) {
  const [text, setText] = useState('')
  const [term, setTerm] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const listId = useId()
  useEffect(() => {
    const timer = setTimeout(() => setTerm(text), 220)
    return () => clearTimeout(timer)
  }, [text])
  const search = usePlaceSearch(term)
  const results = term.trim().length >= 2 ? (search.data ?? []) : []
  const choose = (index: number) => {
    const result = results[index]
    if (!result) return
    onGo([result.lng, result.lat], result.kind === 'incident' ? result.id : null)
    setOpen(false)
  }
  const visible = open && term.trim().length >= 2 && !search.isPending
  return (
    <div className="relative w-72 max-md:min-w-0 max-md:flex-1">
      <Search size={15} className="absolute top-2 left-2 text-muted" aria-hidden />
      <input
        data-search
        role="combobox"
        aria-label="Buscar dirección, lugar o código"
        aria-expanded={visible}
        aria-controls={listId}
        aria-activedescendant={visible && results.length ? `${listId}-${active}` : undefined}
        className="field pl-7"
        placeholder="Dirección, lugar o código"
        value={text}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onChange={(event) => {
          setText(event.target.value)
          setActive(0)
          setOpen(true)
        }}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown') setActive(Math.min(active + 1, results.length - 1))
          else if (event.key === 'ArrowUp') setActive(Math.max(active - 1, 0))
          else if (event.key === 'Enter') choose(active)
          else if (event.key === 'Escape') setOpen(false)
          else return
          event.preventDefault()
        }}
      />
      {visible && (
        <ul
          id={listId}
          role="listbox"
          className="absolute mt-1 max-h-80 w-full overflow-y-auto rounded-md border border-line-strong bg-panel shadow-lg"
        >
          {results.map((result, index) => (
            <li
              key={`${result.kind}-${result.id}`}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              className="cursor-pointer px-3 py-1.5 hover:bg-raised aria-selected:bg-accent-soft"
              onPointerDown={() => choose(index)}
            >
              {result.label}
              <span className="block text-[13px] text-muted">
                {result.detail ?? RESULT_KIND[result.kind]}
              </span>
            </li>
          ))}
          {results.length === 0 && (
            <li className="px-3 py-2 text-muted">
              Sin resultados entre los lugares e incidentes registrados.
            </li>
          )}
        </ul>
      )}
    </div>
  )
}

export function MapToolbar({
  categories,
  category,
  onCategory,
  days,
  onDays,
  measure,
  onMeasure,
  onGo,
  truncated,
}: {
  categories: Category[]
  category: string
  onCategory: (id: string) => void
  days: number
  onDays: (days: number) => void
  measure: LngLat[] | null
  onMeasure: (points: LngLat[] | null) => void
  onGo: (position: LngLat, incidentId: string | null) => void
  truncated: boolean
}) {
  const { layers, toggleLayer } = usePreferences()
  const [open, setOpen] = useState(false)
  const names = {
    sectors: 'Sectores',
    units: 'Unidades',
    places: 'Lugares de interés',
    density: 'Densidad histórica',
  }
  return (
    <div className="pointer-events-none absolute inset-x-3 top-3 z-10 flex flex-wrap items-start gap-2 *:pointer-events-auto">
      <PlaceSearch onGo={onGo} />
      <div className="relative flex rounded-md border border-line-strong bg-panel">
        <IconButton
          label="Capas del mapa"
          active={open}
          className="size-[30px]!"
          onClick={() => setOpen(!open)}
        >
          <Layers size={17} />
        </IconButton>
        <IconButton
          label={measure ? 'Terminar medición' : 'Medir distancia'}
          active={!!measure}
          className="size-[30px]!"
          onClick={() => onMeasure(measure ? null : [])}
        >
          <Ruler size={17} />
        </IconButton>
        {open && (
          <fieldset className="absolute top-full left-0 mt-1 w-60 rounded-md border border-line-strong bg-panel p-3 shadow-lg">
            <legend className="sr-only">Capas del mapa</legend>
            {(Object.keys(names) as (keyof typeof names)[]).map((key) => (
              <label key={key} className="flex items-center gap-2 py-1">
                <input
                  type="checkbox"
                  className="accent-accent"
                  checked={layers[key]}
                  onChange={() => toggleLayer(key)}
                />
                {names[key]}
              </label>
            ))}
            {layers.density && (
              <div className="mt-1 border-t border-line pt-2">
                <select
                  className="field"
                  aria-label="Periodo de la densidad"
                  value={days}
                  onChange={(event) => onDays(Number(event.target.value))}
                >
                  <option value={30}>Últimos 30 días</option>
                  <option value={90}>Últimos 90 días</option>
                  <option value={180}>Últimos 180 días</option>
                </select>
                <p className="mt-1 text-[13px] text-muted">
                  Las zonas con menos de 3 incidentes no se muestran.
                </p>
              </div>
            )}
          </fieldset>
        )}
      </div>
      <select
        className="field w-auto max-md:w-32"
        aria-label="Categoría en el mapa"
        value={category}
        onChange={(event) => onCategory(event.target.value)}
      >
        <option value="">Todas las categorías</option>
        {categories
          .filter((item) => !item.parent_id)
          .map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
      </select>
      {measure && (
        <p
          role="status"
          className="rounded-md border border-line-strong bg-panel px-2.5 py-1 leading-[22px]"
        >
          {measure.length < 2 ? (
            'Haz clic en los puntos que quieras medir'
          ) : (
            <>
              Distancia: <strong>{formatDistance(distanceMetres(measure))}</strong>
              <button
                type="button"
                className="ml-2 text-accent hover:underline"
                onClick={() => onMeasure([])}
              >
                Empezar de nuevo
              </button>
            </>
          )}
        </p>
      )}
      {truncated && (
        <p className="rounded-md border border-line-strong bg-panel px-2.5 py-1 leading-[22px]">
          Se muestran los 2.000 más recientes
        </p>
      )}
    </div>
  )
}
