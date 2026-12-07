import { useState, type FormEvent } from 'react'
import { useSubmit } from '../hooks/useSubmit'
import type { Ticket, TicketPriority, TicketUpdateInput } from '../types/ticket'
import { FormField } from './FormField'
import { SubmitButton } from './SubmitButton'
import { checkLength, LIMITS, type FieldErrors } from './validation'

export interface EditTicketFormProps {
  ticket: Ticket
  onSave: (input: TicketUpdateInput) => Promise<void>
}

const priorities: TicketPriority[] = ['low', 'medium', 'high']

/** Day 16: edits title, description and priority of an existing ticket. Only changed fields are sent. */
export function EditTicketForm({ ticket, onSave }: EditTicketFormProps) {
  const [title, setTitle] = useState(ticket.title)
  const [description, setDescription] = useState(ticket.description)
  const [priority, setPriority] = useState<TicketPriority>(ticket.priority)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState('')
  const [open, setOpen] = useState(false)
  const { submit, pending, error } = useSubmit()

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setMessage('')
    const found: FieldErrors = {}
    const titleError = checkLength('Title', title, LIMITS.title)
    const descriptionError = checkLength('Description', description, LIMITS.description)
    if (titleError) found.title = titleError
    if (descriptionError) found.description = descriptionError
    setErrors(found)
    if (Object.keys(found).length > 0) return

    const changes: TicketUpdateInput = {}
    if (title.trim() !== ticket.title) changes.title = title.trim()
    if (description.trim() !== ticket.description) changes.description = description.trim()
    if (priority !== ticket.priority) changes.priority = priority
    if (Object.keys(changes).length === 0) return setMessage('Nothing to save: no field was changed.')

    const result = await submit(() => onSave(changes))
    if (result === 'busy') return
    if (result !== true) return setErrors(result.fieldErrors)
    setMessage('Ticket saved.')
  }

  // Closed by default: the ticket page shows no extra text fields until the person asks to edit.
  if (!open) {
    return (
      <section aria-labelledby="edit-heading" className="panel">
        <h2 id="edit-heading">Edit ticket</h2>
        <button type="button" aria-expanded={false} aria-controls="edit-ticket-form" onClick={() => setOpen(true)}>
          Edit title, description or priority
        </button>
      </section>
    )
  }

  return (
    <form id="edit-ticket-form" onSubmit={handleSubmit} noValidate aria-labelledby="edit-heading" className="panel">
      <h2 id="edit-heading">Edit ticket</h2>
      <output>{message}</output>
      {error && <p role="alert" className="field-error">{error.detail}</p>}
      <FormField label="Ticket title" hint="3 to 100 characters" error={errors.title}>
        {(field) => <input {...field} value={title} required onChange={(e) => setTitle(e.target.value)} />}
      </FormField>
      <FormField label="Ticket description" hint="Up to 2000 characters" error={errors.description}>
        {(field) => (
          <textarea {...field} rows={3} value={description} required onChange={(e) => setDescription(e.target.value)} />
        )}
      </FormField>
      <FormField label="Ticket priority" error={errors.priority}>
        {(field) => (
          <select
            {...field}
            value={priority}
            onChange={(e) => setPriority(priorities.find((p) => p === e.target.value) ?? ticket.priority)}
          >
            {priorities.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        )}
      </FormField>
      <div className="triage-actions">
        <SubmitButton pending={pending} label="Save changes" pendingLabel="Saving…" />
        <button type="button" onClick={() => setOpen(false)}>Close</button>
      </div>
    </form>
  )
}
