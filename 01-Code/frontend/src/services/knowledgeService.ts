import type { SimilarTickets } from '../types/ticket'
import { request } from './api'

export const SUGGESTIONS = 3

export function getSimilarTickets(ticketId: number, signal?: AbortSignal): Promise<SimilarTickets> {
  if (!Number.isInteger(ticketId)) throw new Error('Ticket id must be an integer')
  return request<SimilarTickets>(`/tickets/${ticketId}/similar?limit=${SUGGESTIONS}`, { signal })
}

export function searchKnowledge(text: string, signal?: AbortSignal): Promise<SimilarTickets> {
  const params = new URLSearchParams({ q: text, limit: String(SUGGESTIONS) })
  return request<SimilarTickets>(`/knowledge/search?${params.toString()}`, { signal })
}
