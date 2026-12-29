import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type Theme = 'dark' | 'light'

interface Preferences {
  theme: Theme
  sidebarOpen: boolean
  layers: { sectors: boolean; units: boolean; places: boolean; density: boolean }
  toggleTheme: () => void
  toggleSidebar: () => void
  toggleLayer: (layer: keyof Preferences['layers']) => void
}

export const usePreferences = create<Preferences>()(
  persist(
    (set) => ({
      theme: 'dark',
      sidebarOpen: false,
      layers: { sectors: true, units: true, places: false, density: false },
      toggleTheme: () => set((state) => ({ theme: state.theme === 'dark' ? 'light' : 'dark' })),
      toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
      toggleLayer: (layer) =>
        set((state) => ({ layers: { ...state.layers, [layer]: !state.layers[layer] } })),
    }),
    { name: 'civitas-preferences', version: 1 },
  ),
)

export interface Toast {
  id: number
  tone: 'info' | 'error'
  text: string
}

interface Live {
  connected: boolean
  toasts: Toast[]
  setConnected: (connected: boolean) => void
  toast: (text: string, tone?: Toast['tone']) => void
  dismiss: (id: number) => void
}

let nextToast = 1

export const useLive = create<Live>()((set) => ({
  connected: false,
  toasts: [],
  setConnected: (connected) => set({ connected }),
  toast: (text, tone = 'info') => {
    const id = nextToast++
    set((state) => ({ toasts: [...state.toasts.slice(-3), { id, tone, text }] }))
    setTimeout(
      () => set((state) => ({ toasts: state.toasts.filter((item) => item.id !== id) })),
      tone === 'error' ? 9000 : 5000,
    )
  },
  dismiss: (id) => set((state) => ({ toasts: state.toasts.filter((item) => item.id !== id) })),
}))

/** Browsers only offer the clipboard on HTTPS and localhost. */
export async function copyText(text: string) {
  const { toast } = useLive.getState()
  try {
    await navigator.clipboard.writeText(text)
    toast(`${text} copiado`)
  } catch {
    toast(`El navegador no permitió copiar ${text}`, 'error')
  }
}
