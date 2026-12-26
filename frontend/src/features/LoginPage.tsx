import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api/client'
import { useMeta } from '../api/session'
import type { Me } from '../api/types'
import { Button, ErrorNote, Field } from '../components/ui'

export function LoginPage() {
  const client = useQueryClient()
  const meta = useMeta().data
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const login = useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<Me>('/auth/login', { method: 'POST', body }),
    onSuccess: (me) => client.setQueryData(['me'], me),
  })
  return (
    <main className="grid min-h-full place-items-center p-6">
      <div
        className={`grid w-full overflow-hidden rounded-lg border border-line-strong bg-panel ${meta?.demo_mode ? 'max-w-3xl md:grid-cols-[1fr_1.05fr]' : 'max-w-sm'}`}
      >
        <form
          className="space-y-4 p-7"
          onSubmit={(event) => {
            event.preventDefault()
            login.mutate({ email, password })
          }}
        >
          <div className="flex items-center gap-2.5">
            <img src="/icon.svg" alt="" className="size-9" />
            <h1 className="text-xl font-bold tracking-wide">CIVITAS</h1>
          </div>
          <p className="text-muted">Gestión de seguridad y operaciones municipales.</p>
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
        {meta?.demo_mode && (
          <section className="border-t border-line bg-raised p-7 md:border-t-0 md:border-l">
            <h2 className="font-semibold">Entrar a la demostración</h2>
            <p className="mt-1 mb-3 text-muted">
              Personas, unidades e incidentes son ficticios. Los datos se reinician cada cierto
              tiempo.
            </p>
            <ul className="space-y-1">
              {meta.demo_accounts.map((account) => (
                <li key={account.email}>
                  <button
                    type="button"
                    disabled={login.isPending}
                    className="w-full rounded-md border border-line bg-panel px-3 py-1.5 text-left hover:border-accent"
                    onClick={() =>
                      login.mutate({ email: account.email, password: meta.demo_password ?? '' })
                    }
                  >
                    {account.role}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </main>
  )
}
