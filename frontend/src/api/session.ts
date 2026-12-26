import { useQuery } from '@tanstack/react-query'
import { createContext, useContext } from 'react'
import { api } from './client'
import type { Me, Meta, Permission } from './types'

export const useMeta = () =>
  useQuery({ queryKey: ['meta'], queryFn: () => api<Meta>('/meta'), staleTime: Infinity })

export const SessionContext = createContext<Me | null>(null)

export function useSession() {
  const me = useContext(SessionContext)
  if (!me) throw new Error('useSession requires a signed-in user')
  return {
    me,
    timeZone: me.organization?.timezone ?? 'America/Santiago',
    can: (...permissions: Permission[]) =>
      permissions.some((permission) => me.permissions.includes(permission)),
  }
}
