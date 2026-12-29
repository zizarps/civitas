import { useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useLive } from '../stores'
import { API } from './client'
import type { Resource } from './types'

interface Message {
  type: string
  data: { title?: string; units?: { id: string; lng: number; lat: number }[] }
}

const AFFECTED: Record<string, string[]> = {
  'incident.created': ['incidents', 'map-incidents', 'overview', 'activity'],
  'incident.updated': ['incidents', 'map-incidents', 'incident', 'overview', 'activity'],
  'resource.updated': ['resources', 'resource-logs', 'overview', 'candidates'],
  'shift.updated': ['shifts', 'overview'],
  'community.updated': ['community'],
  'territory.updated': ['sectors', 'places'],
  'notification.created': ['notifications'],
}

function moveUnits(client: QueryClient, units: { id: string; lng: number; lat: number }[]) {
  const positions = new Map(units.map((unit) => [unit.id, unit]))
  client.setQueryData<Resource[]>(['resources'], (current) =>
    current?.map((resource) => {
      const position = positions.get(resource.id)
      return position ? { ...resource, lng: position.lng, lat: position.lat } : resource
    }),
  )
}

export function useRealtime(enabled: boolean) {
  const client = useQueryClient()
  useEffect(() => {
    if (!enabled) return
    let socket: WebSocket
    let retry: ReturnType<typeof setTimeout>
    let flush: ReturnType<typeof setTimeout> | undefined
    let attempts = 0
    let stopped = false
    const pending = new Set<string>()
    const { setConnected, toast } = useLive.getState()

    // A dispatch emits several events at once; one refetch covers them all.
    const invalidate = (keys: string[]) => {
      keys.forEach((key) => pending.add(key))
      flush ??= setTimeout(() => {
        flush = undefined
        pending.forEach((key) => void client.invalidateQueries({ queryKey: [key] }))
        pending.clear()
      }, 250)
    }

    const connect = () => {
      const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
      socket = new WebSocket(`${scheme}://${location.host}${API}/ws`)
      socket.onopen = () => {
        // Anything could have happened while disconnected.
        if (attempts > 0) void client.invalidateQueries()
        attempts = 0
        setConnected(true)
      }
      socket.onmessage = (event: MessageEvent<string>) => {
        const message = JSON.parse(event.data) as Message
        if (message.type === 'resources.moved') moveUnits(client, message.data.units ?? [])
        else if (message.type === 'resync') void client.invalidateQueries()
        else invalidate(AFFECTED[message.type] ?? [])
        if (message.type === 'notification.created' && message.data.title) toast(message.data.title)
      }
      socket.onclose = () => {
        if (stopped) return
        setConnected(false)
        attempts += 1
        // The session may be what ended: asking for it again decides.
        if (attempts === 2) void client.invalidateQueries({ queryKey: ['me'] })
        retry = setTimeout(connect, Math.min(15_000, 800 * 2 ** attempts))
      }
    }
    connect()
    return () => {
      stopped = true
      clearTimeout(retry)
      clearTimeout(flush)
      socket.close()
      setConnected(false)
    }
  }, [client, enabled])
}
