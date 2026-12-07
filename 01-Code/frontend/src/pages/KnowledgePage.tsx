import { useState, type FormEvent, type RefObject } from 'react'
import { EmptyState } from '../components/EmptyState'
import { ErrorState } from '../components/ErrorState'
import { FormField } from '../components/FormField'
import { SubmitButton } from '../components/SubmitButton'
import { SuggestionList } from '../components/SuggestionList'
import { useSubmit } from '../hooks/useSubmit'
import { searchKnowledge } from '../services/knowledgeService'
import type { SimilarTickets } from '../types/ticket'

export interface KnowledgePageProps {
  headingRef: RefObject<HTMLHeadingElement | null>
}

/** Day 17: search resolved tickets by meaning, not by keyword. */
export function KnowledgePage({ headingRef }: KnowledgePageProps) {
  const [text, setText] = useState('')
  const [tooShort, setTooShort] = useState(false)
  const [result, setResult] = useState<SimilarTickets | null>(null)
  const { submit, pending, error } = useSubmit()

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const query = text.trim()
    setTooShort(query.length < 3)
    if (query.length < 3) return
    setResult(null)
    await submit(async () => setResult(await searchKnowledge(query)))
  }

  return (
    <>
      <title>Knowledge base – Support tickets</title>
      <h1 ref={headingRef} tabIndex={-1}>Knowledge base</h1>
      <section className="panel" aria-labelledby="kb-search-heading">
        <h2 id="kb-search-heading">Search resolved tickets</h2>
        <form onSubmit={handleSubmit} noValidate>
          <FormField
            label="Describe the problem"
            hint="In your own words; tickets with the same meaning are found even with different words."
            error={tooShort ? 'Enter at least 3 characters.' : undefined}
          >
            {(field) => (
              <textarea {...field} rows={3} maxLength={500} value={text} onChange={(e) => setText(e.target.value)} />
            )}
          </FormField>
          <SubmitButton pending={pending} label="Search" pendingLabel="Searching…" />
        </form>
      </section>
      <section className="panel" aria-labelledby="kb-results-heading" aria-busy={pending}>
        <h2 id="kb-results-heading">Suggestions</h2>
        {error && <ErrorState message={error.detail} />}
        {!result && !error && <p className="hint">The 3 closest resolved tickets appear here.</p>}
        {result?.items.length === 0 && <EmptyState message="No resolved tickets match yet." />}
        {result && result.items.length > 0 && (
          <>
            <SuggestionList items={result.items} />
            <p className="hint">Model: {result.model}</p>
          </>
        )}
      </section>
    </>
  )
}
