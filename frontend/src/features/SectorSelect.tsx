import type { SelectHTMLAttributes } from 'react'
import { useAllSectors } from './incidents/queries'

type Props = Omit<SelectHTMLAttributes<HTMLSelectElement>, 'onChange'> & {
  value: string
  onChange: (value: string) => void
  empty?: string
  /** For filters over past records, which may belong to archived sectors. */
  archived?: boolean
}

export function SectorSelect({
  value,
  onChange,
  empty = 'Sin sector',
  archived = false,
  className = 'field',
  ...rest
}: Props) {
  const sectors = useAllSectors()
  return (
    <select
      className={className}
      {...rest}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="">{empty}</option>
      {sectors.data?.features
        .filter((item) => archived || item.properties.is_active || item.id === value)
        .map((item) => (
          <option key={item.id} value={item.id}>
            {String(item.properties.name)}
            {!item.properties.is_active && ' (archivado)'}
          </option>
        ))}
    </select>
  )
}
