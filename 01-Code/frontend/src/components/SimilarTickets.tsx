import { useCallback } from 'react'
import { useRequest } from '../hooks/useRequest'
import { getSimilarTickets } from '../services/knowledgeService'
import type { Ticket } from '../types/ticket'
import { EmptyState } from './EmptyState'
import { ErrorState } from './ErrorState'
import { LoadingState } from './LoadingState'
import { SuggestionList } from './SuggestionList'

export interface SimilarTicketsProps {
  ticket: Ticket
}

/** Day 17: the 3 most similar resolved tickets, loaded again when the ticket's text changes. */
export function SimilarTickets({ ticket }: SimilarTicketsProps) {
  const load = useCallback((signal: AbortSignal) => getSimilarTickets(ticket.id, signal), [ticket.id])
  const { status, data, error, reload } = useRequest(`similar-${ticket.id}-${ticket.title}-${ticket.description}`, load)

  return (
    <section aria-labelledby="similar-heading" className="panel">
      <h2 id="similar-heading">Similar resolved tickets</h2>
      {status === 'loading' && <LoadingState message="Looking for similar resolved tickets…" />}
      {error && <ErrorState message={error.detail} onRetry={reload} />}
      {data?.items.length === 0 && <EmptyState message="No similar resolved tickets yet." />}
      {data && data.items.length > 0 && <SuggestionList items={data.items} />}
    </section>
  )
}
