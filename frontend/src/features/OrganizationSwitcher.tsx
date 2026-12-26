import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { useSession } from '../api/session'
import type { Me, Organization } from '../api/types'
import { useLive } from '../stores'

export function OrganizationSwitcher() {
  const { me } = useSession()
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  const organizations = useQuery({
    queryKey: ['organizations'],
    queryFn: () => api<Organization[]>('/organizations'),
  })
  const enter = useMutation({
    mutationFn: (id: string) => api<Me>(`/organizations/${id}/enter`, { method: 'POST' }),
    // Reloading guarantees that nothing from the previous organization stays in memory.
    onSuccess: () => location.assign('/'),
    onError: (error) => {
      toast(error.message, 'error')
      void client.invalidateQueries({ queryKey: ['me'] })
    },
  })
  return (
    <select
      aria-label="Organización"
      className="field w-auto max-w-72"
      value={me.organization?.id ?? ''}
      disabled={enter.isPending}
      onChange={(event) => enter.mutate(event.target.value)}
    >
      {!me.organization && <option value="">Selecciona una organización</option>}
      {(organizations.data ?? (me.organization ? [me.organization] : [])).map((item) => (
        <option key={item.id} value={item.id}>
          {item.name}
        </option>
      ))}
    </select>
  )
}
