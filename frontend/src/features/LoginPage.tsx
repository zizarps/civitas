import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client'
import { useMeta } from '../api/session'
import type { Me, Meta } from '../api/types'
import { Button, ErrorNote, Field } from '../components/ui'

type Credentials = { email: string; password: string }

function DemoAccounts({
  meta,
  busy,
  onEnter,
}: {
  meta: Meta
  busy: boolean
  onEnter: (credentials: Credentials) => void
}) {
  return (
    <section className="mt-8 border-t border-line pt-6">
      <h2 className="text-base font-semibold">Entrar a la demostración</h2>
      <p className="mt-1 mb-3 text-muted">
        Elige un rol. Las personas, unidades e incidentes son ficticios y los datos se reinician
        cada cierto tiempo.
      </p>
      <ul className="-mx-3">
        {meta.demo_accounts.map((account) => (
          <li key={account.email}>
            <button
              type="button"
              disabled={busy}
              aria-labelledby={`role-${account.email}`}
              aria-describedby={`summary-${account.email}`}
              className="w-full rounded-md px-3 py-1.5 text-left hover:bg-accent-soft disabled:opacity-60"
              onClick={() => onEnter({ email: account.email, password: meta.demo_password ?? '' })}
            >
              <span id={`role-${account.email}`} className="block font-medium">
                {account.role}
              </span>
              <span id={`summary-${account.email}`} className="block text-[13px] text-muted">
                {account.summary}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** The streets where the demo takes place. */
function Streets() {
  return (
    <div className="relative hidden flex-1 overflow-hidden md:block">
      <div
        aria-hidden
        className="absolute inset-0 bg-line-strong [mask:url(/streets.svg)_60%_25%/165%_no-repeat]"
      />
      <p className="absolute right-0 bottom-0 bg-canvas px-2 py-1 text-[13px] text-muted">
        Calles de Santiago,{' '}
        <a
          className="underline hover:text-ink"
          href="https://www.openstreetmap.org/copyright"
          target="_blank"
          rel="noreferrer"
        >
          © colaboradores de OpenStreetMap
        </a>
      </p>
    </div>
  )
}

export function LoginPage() {
  const client = useQueryClient()
  const meta = useMeta().data
  const demo = meta?.demo_mode ?? false
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const login = useMutation({
    mutationFn: (body: Credentials) => api<Me>('/auth/login', { method: 'POST', body }),
    onSuccess: (me) => client.setQueryData(['me'], me),
  })
  return (
    <div className={demo ? 'flex h-full' : 'grid min-h-full place-items-center p-6'}>
      <main
        className={
          demo
            ? 'h-full w-full overflow-y-auto border-line-strong bg-panel px-8 py-8 md:w-[26rem] md:shrink-0 md:border-r'
            : 'w-full max-w-sm rounded-lg border border-line-strong bg-panel p-7'
        }
      >
        <div className="flex items-center gap-2.5">
          <img src="/icon.svg" alt="" className="size-9" />
          <h1 className="text-xl font-bold tracking-wide">CIVITAS</h1>
        </div>
        <p className="mt-2 text-muted">Gestión de seguridad y operaciones municipales.</p>
        <form
          className="mt-6 space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            login.mutate({ email, password })
          }}
        >
          <Field label="Correo">
            <input
              className="field"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </Field>
          <Field label="Contraseña">
            <input
              className="field"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </Field>
          <ErrorNote error={login.error} />
          <Button type="submit" variant="primary" className="w-full" busy={login.isPending}>
            Iniciar sesión
          </Button>
        </form>
        {meta && demo && <DemoAccounts meta={meta} busy={login.isPending} onEnter={login.mutate} />}
      </main>
      {demo && <Streets />}
    </div>
  )
}
