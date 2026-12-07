// Day 17 debugging lab: the planted bug (found with a DevTools breakpoint in TicketFilters.tsx line 33) wrote
// the chosen priority into `status`, so the list request asked for status=high and the API answered 422.
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { TicketFilters } from './TicketFilters'

test('choosing a priority changes only the priority filter', async () => {
  const onChange = vi.fn()
  render(<TicketFilters filters={{ status: 'open' }} onChange={onChange} />)
  await userEvent.selectOptions(screen.getByLabelText('Priority filter'), 'high')
  expect(onChange).toHaveBeenCalledWith({ status: 'open', priority: 'high' })
})

test('choosing a status changes only the status filter', async () => {
  const onChange = vi.fn()
  render(<TicketFilters filters={{ priority: 'low' }} onChange={onChange} />)
  await userEvent.selectOptions(screen.getByLabelText('Status'), 'in_progress')
  expect(onChange).toHaveBeenCalledWith({ priority: 'low', status: 'in_progress' })
})
