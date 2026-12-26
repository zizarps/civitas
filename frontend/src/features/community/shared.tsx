import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Params } from '../../api/client'
import type { CommunityOrganization, Department, RequestStatus } from '../../api/types'
import { requestStatusLabel } from '../../lib/labels'
import { useLive } from '../../stores'
import { useSectors } from '../incidents/queries'

/** Everything here shares one root key: a live change refreshes the whole module. */
export function useCommunity<T>(path: string, params: Params = {}) {
  return useQuery({
    queryKey: ['community', path, params],
    queryFn: () => api<T>(`/community/${path}`, { params }),
    placeholderData: (previous, query) => (query?.queryKey[1] === path ? previous : undefined),
  })
}

export function useCommunityAction<T, R = unknown>(
  request: (input: T) => { path: string; method?: string; body?: unknown },
  success: string,
) {
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  return useMutation({
    mutationFn: (input: T) => {
      const { path, method = 'POST', body } = request(input)
      return api<R>(`/community/${path}`, { method, body })
    },
    onSuccess: () => toast(success),
    onSettled: () => client.invalidateQueries({ queryKey: ['community'] }),
  })
}

export const useDepartments = () => useCommunity<Department[]>('departments')
export const useOrganizations = () => useCommunity<CommunityOrganization[]>('organizations')

interface SelectProps {
  id?: string
  value: string
  onChange: (value: string) => void
  required?: boolean
  'aria-label'?: string
}

export function SectorSelect({
  onChange,
  empty = 'Sin sector',
  ...rest
}: SelectProps & { empty?: string }) {
  const sectors = useSectors()
  return (
    <select className="field" {...rest} onChange={(event) => onChange(event.target.value)}>
      <option value="">{empty}</option>
      {sectors.data?.features.map((item) => (
        <option key={item.id} value={item.id}>
          {String(item.properties.name)}
        </option>
      ))}
    </select>
  )
}

export function DepartmentSelect({
  onChange,
  value,
  empty = 'Elige un departamento',
  ...rest
}: SelectProps & { empty?: string }) {
  const departments = useDepartments()
  return (
    <select
      className="field"
      {...rest}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="">{empty}</option>
      {departments.data
        ?.filter((item) => item.is_active || item.id === value)
        .map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
          </option>
        ))}
    </select>
  )
}

export function OrganizationSelect({ onChange, value, ...rest }: SelectProps) {
  const organizations = useOrganizations()
  return (
    <select
      className="field"
      {...rest}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="">Ninguna</option>
      {organizations.data
        ?.filter((item) => item.is_active || item.id === value)
        .map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
          </option>
        ))}
    </select>
  )
}

export function RequestStatusTag({ status }: { status: RequestStatus }) {
  const style =
    status === 'resolved' || status === 'rejected'
      ? 'text-muted border-line'
      : status === 'received'
        ? 'border-line-strong'
        : 'border-transparent bg-accent-soft text-accent'
  return (
    <span
      className={`inline-block rounded-sm border px-1.5 text-[13px] whitespace-nowrap ${style}`}
    >
      {requestStatusLabel[status]}
    </span>
  )
}
