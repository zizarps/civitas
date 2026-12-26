export const API = '/api/v1'

export interface FieldProblem {
  field: string
  message: string
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: unknown = null,
  ) {
    super(message)
  }

  get fields(): FieldProblem[] {
    return this.code === 'validation_error' ? (this.details as FieldProblem[]) : []
  }
}

export type Params = Record<
  string,
  string | number | boolean | readonly string[] | null | undefined
>

export function query(params: Params): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === '' || value === false) continue
    if (Array.isArray(value)) for (const item of value) search.append(key, String(item))
    else search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown; params?: Params; signal?: AbortSignal } = {},
): Promise<T> {
  const { method = 'GET', body, params = {}, signal } = options
  const isForm = body instanceof FormData
  let response: Response
  try {
    response = await fetch(`${API}${path}${query(params)}`, {
      method,
      signal,
      credentials: 'same-origin',
      headers: body !== undefined && !isForm ? { 'Content-Type': 'application/json' } : undefined,
      body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network', 'No hay conexión con el servidor. Revisa la red y reintenta.')
  }
  if (response.status === 204) return undefined as T
  const payload: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const error = (
      payload as { error?: { code: string; message: string; details: unknown } } | null
    )?.error
    throw new ApiError(
      response.status,
      error?.code ?? 'unknown',
      error?.message ?? `El servidor respondió con un error (${response.status}).`,
      error?.details,
    )
  }
  return payload as T
}
