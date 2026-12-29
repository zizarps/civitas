import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Keyboard, LogOut, Moon, PanelLeft, Sun } from 'lucide-react'
import { useEffect, useEffectEvent, useRef, useState, type ReactNode } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router'
import { api } from '../api/client'
import { useRealtime } from '../api/realtime'
import { useMeta, useSession } from '../api/session'
import type { Permission } from '../api/types'
import { Notifications } from '../features/Notifications'
import { OrganizationSwitcher } from '../features/OrganizationSwitcher'
import { useLive, usePreferences } from '../stores'
import { MODULES } from './modules'
import { Dialog, IconButton } from './ui'

function isTyping(target: EventTarget | null) {
  return target instanceof HTMLElement && !!target.closest('input, textarea, select, dialog')
}

function Shortcuts({ onClose }: { onClose: () => void }) {
  const { can } = useSession()
  const rows: [string, string][] = [
    ...(can('incidents.create') ? [['n', 'Registrar un incidente'] as [string, string]] : []),
    ['/', 'Ir al buscador'],
    ...MODULES.filter((module) => can(...module.permissions)).map((module): [string, string] => [
      `g ${module.key}`,
      `Abrir ${module.label}`,
    ]),
    ['?', 'Mostrar esta ayuda'],
  ]
  return (
    <Dialog title="Atajos de teclado" onClose={onClose}>
      <dl className="grid grid-cols-[5rem_1fr] gap-y-2">
        {rows.map(([keys, action]) => (
          <div key={keys} className="contents">
            <dt className="flex gap-1">
              {keys.split(' ').map((key) => (
                <kbd
                  key={key}
                  className="min-w-6 rounded-sm border border-line-strong bg-raised px-1.5 text-center font-sans"
                >
                  {key}
                </kbd>
              ))}
            </dt>
            <dd>{action}</dd>
          </div>
        ))}
      </dl>
    </Dialog>
  )
}

export function Shell({ children }: { children: ReactNode }) {
  const { me, can } = useSession()
  useRealtime(me.organization !== null)
  const { theme, toggleTheme, sidebarOpen, toggleSidebar } = usePreferences()
  const connected = useLive((state) => state.connected)
  const toast = useLive((state) => state.toast)
  const demo = useMeta().data?.demo_mode
  const client = useQueryClient()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const title = MODULES.find((module) => module.path === pathname)?.label
  const [help, setHelp] = useState(false)
  const chord = useRef(0)
  const logout = useMutation({
    mutationFn: () => api('/auth/logout', { method: 'POST' }),
    // Reloading leaves nothing of this account on screen or in memory for the next person.
    onSuccess: () => location.assign('/'),
    onError: (error) => {
      toast(error.message, 'error')
      void client.invalidateQueries({ queryKey: ['me'] })
    },
  })

  const onKey = useEffectEvent((event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return
    if (Date.now() - chord.current < 1200) {
      chord.current = 0
      const module = MODULES.find((item) => item.key === event.key)
      if (module && can(...module.permissions)) navigate(module.path)
      return
    }
    if (event.key === 'g') chord.current = Date.now()
    else if (event.key === '?') setHelp(true)
    else if (event.key === '/') {
      event.preventDefault()
      document.querySelector<HTMLInputElement>('[data-search]')?.focus()
    } else if (event.key === 'n' && can('incidents.create' satisfies Permission)) {
      event.preventDefault()
      navigate('/incidentes?nuevo=1')
    }
  })
  useEffect(() => {
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="flex h-full flex-col">
      <title>{title ? `${title} | CIVITAS` : 'CIVITAS'}</title>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-panel focus:p-2"
      >
        Saltar al contenido
      </a>
      <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line bg-panel px-2">
        <IconButton
          label={sidebarOpen ? 'Contraer menú' : 'Expandir menú'}
          aria-expanded={sidebarOpen}
          className="max-md:hidden"
          onClick={toggleSidebar}
        >
          <PanelLeft size={18} />
        </IconButton>
        <img src="/icon.svg" alt="" className="size-6" />
        <span className="font-bold tracking-wide">CIVITAS</span>
        {me.organization && <span className="mx-1 h-5 w-px bg-line-strong" aria-hidden />}
        {can('platform.manage') ? (
          <OrganizationSwitcher />
        ) : (
          <span className="truncate">{me.organization?.name}</span>
        )}
        {demo && (
          <span className="hidden rounded-sm border border-line-strong px-1.5 text-[13px] text-muted md:inline">
            Datos ficticios
          </span>
        )}
        <div className="ml-auto flex items-center gap-1">
          {me.organization && (
            <span
              role="status"
              className={`mr-2 hidden items-center gap-1.5 text-[13px] sm:inline-flex ${connected ? 'text-muted' : 'text-critical'}`}
            >
              <span
                aria-hidden
                className={`size-2 rounded-full ${connected ? 'bg-good' : 'border-2 border-critical'}`}
              />
              {connected ? 'En vivo' : 'Reconectando'}
            </span>
          )}
          {me.organization && <Notifications />}
          <IconButton
            label="Atajos de teclado"
            className="max-md:hidden"
            onClick={() => setHelp(true)}
          >
            <Keyboard size={18} />
          </IconButton>
          <IconButton
            label={theme === 'dark' ? 'Usar tema claro' : 'Usar tema oscuro'}
            onClick={toggleTheme}
          >
            {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
          </IconButton>
          <div className="mx-2 hidden leading-tight md:block">
            <p className="font-medium">{me.full_name}</p>
            <p className="text-[12px] text-muted">{me.role}</p>
          </div>
          <IconButton label="Cerrar sesión" onClick={() => logout.mutate()}>
            <LogOut size={18} />
          </IconButton>
        </div>
      </header>
      <div className="flex min-h-0 flex-1 max-md:flex-col-reverse">
        <nav
          aria-label="Módulos"
          className={`shrink-0 border-line bg-panel p-1.5 max-md:flex max-md:justify-around max-md:border-t md:space-y-0.5 md:border-r ${sidebarOpen ? 'md:w-48' : 'md:w-[52px]'}`}
        >
          {MODULES.filter((module) => can(...module.permissions)).map(
            ({ path, label, icon: Icon }) => (
              <NavLink
                key={path}
                to={path}
                title={sidebarOpen ? undefined : label}
                aria-label={label}
                className={({ isActive }) =>
                  `flex h-10 items-center gap-3 rounded-md px-2.5 ${isActive ? 'bg-accent-soft font-semibold text-accent' : 'text-muted hover:bg-raised hover:text-ink'}`
                }
              >
                <Icon size={19} className="shrink-0" aria-hidden />
                <span
                  className={`max-md:hidden max-md:in-aria-[current=page]:inline ${sidebarOpen ? '' : 'md:hidden'}`}
                >
                  {label}
                </span>
              </NavLink>
            ),
          )}
        </nav>
        <main id="main" className="min-h-0 min-w-0 flex-1 overflow-hidden">
          {children}
        </main>
      </div>
      {help && <Shortcuts onClose={() => setHelp(false)} />}
    </div>
  )
}
