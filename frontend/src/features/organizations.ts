import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import type { Me, OrganizationSummary } from '../api/types'
import { useLive } from '../stores'

/** Every municipality of the platform. Only for superadministrators. */
export const useAllOrganizations = (enabled = true) =>
  useQuery({
    queryKey: ['organizations'],
    queryFn: () => api<OrganizationSummary[]>('/organizations'),
    // The database would put "Ñuñoa" last.
    select: (items) => items.toSorted((a, b) => a.name.localeCompare(b.name, 'es')),
    enabled,
  })

export function useEnterOrganization() {
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  return useMutation({
    mutationFn: (id: string) => api<Me>(`/organizations/${id}/enter`, { method: 'POST' }),
    // Reloading guarantees that nothing from the previous organization stays in memory.
    onSuccess: () => location.assign('/'),
    onError: (error) => {
      toast(error.message, 'error')
      void client.invalidateQueries({ queryKey: ['me'] })
    },
  })
}
