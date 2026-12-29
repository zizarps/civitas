import { useSession } from '../api/session'
import { useAllOrganizations, useEnterOrganization } from './organizations'

export function OrganizationSwitcher() {
  const { me } = useSession()
  const organizations = useAllOrganizations()
  const enter = useEnterOrganization()
  if (organizations.data?.length === 0) return null
  return (
    <select
      aria-label="Municipio"
      className="field w-auto max-w-72 min-w-0"
      value={me.organization?.id ?? ''}
      disabled={enter.isPending}
      onChange={(event) => enter.mutate(event.target.value)}
    >
      {!me.organization && <option value="">Elige un municipio</option>}
      {!organizations.data && me.organization && (
        <option value={me.organization.id}>{me.organization.name}</option>
      )}
      {organizations.data?.map((item) => (
        <option key={item.id} value={item.id}>
          {item.is_active ? item.name : `${item.name} (desactivado)`}
        </option>
      ))}
    </select>
  )
}
