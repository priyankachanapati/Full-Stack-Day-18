import type { SimilarTicket } from '../types/ticket'
import { StatusBadge } from './StatusBadge'

export interface SuggestionListProps {
  items: SimilarTicket[]
}

/** Similar resolved tickets, closest first, each with its similarity score and resolution note. */
export function SuggestionList({ items }: SuggestionListProps) {
  return (
    <ol className="suggestions">
      {items.map((item) => {
        const percent = Math.round(item.score * 100)
        return (
          <li key={item.ticket_id} className="suggestion">
            <p className="suggestion__title">
              <a href={`#/tickets/${item.ticket_id}`}>{item.title}</a> <StatusBadge status={item.status} />
            </p>
            <p className="suggestion__score">
              <meter min={0} max={1} value={item.score} aria-label={`Similarity ${percent}%`} />{' '}
              <span>Similarity {percent}%</span> <span className="hint">(score {item.score.toFixed(2)})</span>
            </p>
            <p className="suggestion__resolution">
              {item.resolution ? <>Resolution: {item.resolution}</> : <span className="hint">No resolution note.</span>}
            </p>
          </li>
        )
      })}
    </ol>
  )
}
