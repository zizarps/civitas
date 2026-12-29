import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError, type Params } from '../../api/client'
import type {
  Category,
  FeatureCollection,
  IncidentDetail,
  Resource,
  SearchResult,
} from '../../api/types'
import { useLive } from '../../stores'

export const useCategories = () =>
  useQuery({
    queryKey: ['categories'],
    queryFn: () => api<Category[]>('/incident-categories'),
    staleTime: 300_000,
  })

const sectorsQuery = queryOptions({
  queryKey: ['sectors'],
  queryFn: () => api<FeatureCollection>('/geo/sectors'),
  staleTime: Infinity,
})
const inUse = (data: FeatureCollection): FeatureCollection => ({
  ...data,
  features: data.features.filter((sector) => sector.properties.is_active),
})

/** With the archived ones, which past records still name. */
export const useAllSectors = () => useQuery(sectorsQuery)
export const useSectors = () => useQuery({ ...sectorsQuery, select: inUse })

export const usePlaces = (enabled = true) =>
  useQuery({
    queryKey: ['places'],
    queryFn: () => api<FeatureCollection>('/geo/points-of-interest'),
    enabled,
    staleTime: Infinity,
  })

export const useResources = (enabled = true) =>
  useQuery({ queryKey: ['resources'], queryFn: () => api<Resource[]>('/resources'), enabled })

export const useMapIncidents = (params: Params) =>
  useQuery({
    queryKey: ['map-incidents', params],
    queryFn: () => api<FeatureCollection>('/geo/incidents', { params }),
    placeholderData: (previous) => previous,
  })

export const usePlaceSearch = (q: string) =>
  useQuery({
    queryKey: ['place-search', q],
    queryFn: ({ signal }) => api<SearchResult[]>('/geo/search', { params: { q }, signal }),
    enabled: q.trim().length >= 2,
    placeholderData: (previous) => previous,
  })

/** Any change to an incident: refreshes what depends on it and reports failures. */
export function useIncidentAction<T>(
  incidentId: string,
  request: (input: T) => { path: string; method?: string; body?: unknown },
  success?: string,
) {
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  return useMutation({
    mutationFn: (input: T) => {
      const { path, method = 'POST', body } = request(input)
      return api<unknown>(path, { method, body })
    },
    onSuccess: () => {
      if (success) toast(success)
    },
    onError: (error) => {
      if (!(error instanceof ApiError && error.fields.length)) toast(error.message, 'error')
    },
    onSettled: () =>
      Promise.all(
        [
          ['incident', incidentId],
          ['incidents'],
          ['map-incidents'],
          ['resources'],
          ['candidates'],
          ['overview'],
          ['activity'],
        ].map((queryKey) => client.invalidateQueries({ queryKey })),
      ),
  })
}

export const useIncident = (id: string | null) =>
  useQuery({
    queryKey: ['incident', id],
    queryFn: () => api<IncidentDetail>(`/incidents/${id}`),
    enabled: !!id,
  })
