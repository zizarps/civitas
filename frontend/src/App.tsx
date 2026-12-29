import { useQuery } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { api, ApiError } from './api/client'
import { SessionContext } from './api/session'
import type { Me } from './api/types'
import { homeFor, MODULES } from './components/modules'
import { Shell } from './components/Shell'
import { Empty, ErrorNote, Skeletons, Toasts } from './components/ui'
import { LoginPage } from './features/LoginPage'

const PAGES = {
  '/operaciones': lazy(() => import('./features/operations/OperationsPage')),
  '/incidentes': lazy(() => import('./features/incidents/IncidentsPage')),
  '/recursos': lazy(() => import('./features/ResourcesPage')),
  '/turnos': lazy(() => import('./features/ShiftsPage')),
  '/comunidad': lazy(() => import('./features/community/CommunityPage')),
  '/estadisticas': lazy(() => import('./features/AnalyticsPage')),
  '/administracion': lazy(() => import('./features/AdminPage')),
}

export function App() {
  const me = useQuery({ queryKey: ['me'], queryFn: () => api<Me>('/auth/me'), staleTime: 60_000 })
  if (me.isPending) return <Skeletons rows={3} />
  const signedOut = me.error instanceof ApiError && me.error.status === 401
  if (signedOut) return <LoginPage />
  if (!me.data)
    return (
      <div className="mx-auto max-w-md p-8">
        <ErrorNote error={me.error} onRetry={() => void me.refetch()} />
      </div>
    )
  // Everything else happens inside a municipality. Without one, only creating it makes sense.
  const user = me.data.organization
    ? me.data
    : { ...me.data, permissions: me.data.permissions.filter((key) => key === 'platform.manage') }
  const allowed = MODULES.filter((module) =>
    module.permissions.some((permission) => user.permissions.includes(permission)),
  )
  return (
    <SessionContext value={user}>
      <BrowserRouter>
        <Shell>
          <Suspense fallback={<Skeletons rows={6} />}>
            <Routes>
              <Route index element={<Navigate to={homeFor(user)} replace />} />
              {allowed.map(({ path }) => {
                const Page = PAGES[path]
                return <Route key={path} path={path} element={<Page />} />
              })}
              <Route
                path="*"
                element={
                  <Empty title="Esta página no existe o tu rol no tiene acceso a ella.">
                    Elige un módulo en el menú lateral.
                  </Empty>
                }
              />
            </Routes>
          </Suspense>
        </Shell>
      </BrowserRouter>
      <Toasts />
    </SessionContext>
  )
}
