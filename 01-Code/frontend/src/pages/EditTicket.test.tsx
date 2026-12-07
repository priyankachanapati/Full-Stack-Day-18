import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { installFakeApi, json, makeTicket, problem } from '../test/fakeApi'

let api: ReturnType<typeof installFakeApi>

beforeEach(() => {
  window.location.hash = '#/tickets/7'
  api = installFakeApi()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

const form = () => within(screen.getByRole('form', { name: 'Edit ticket' }))
const patches = () => api.calls.filter((c) => c.method === 'PATCH' && c.path === '/tickets/7')

async function open() {
  render(<App />)
  await screen.findByRole('heading', { level: 1, name: 'Laptop does not start' })
  await userEvent.click(screen.getByRole('button', { name: 'Edit title, description or priority' }))
}

test('the edit fields are hidden until the person opens the form', async () => {
  render(<App />)
  await screen.findByRole('heading', { level: 1, name: 'Laptop does not start' })
  expect(screen.queryByLabelText('Ticket title')).toBeNull()
  const toggle = screen.getByRole('button', { name: 'Edit title, description or priority' })
  expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(toggle)
  expect(form().getByLabelText('Ticket title')).toBeVisible()
  await userEvent.click(form().getByRole('button', { name: 'Close' }))
  expect(screen.queryByLabelText('Ticket title')).toBeNull()
})

test('the form starts with the ticket values', async () => {
  await open()
  expect(form().getByLabelText('Ticket title')).toHaveValue('Laptop does not start')
  expect(form().getByLabelText('Ticket description')).toHaveValue('Blinks twice')
  expect(form().getByLabelText('Ticket priority')).toHaveValue('high')
})

test('only the changed fields are sent and the details show the saved values', async () => {
  api.on('PATCH /tickets/7', ({ body }) => {
    const updated = makeTicket({ ...(body as object) })
    api.state.tickets = [updated]
    return json(updated)
  })
  await open()
  await userEvent.selectOptions(form().getByLabelText('Ticket priority'), 'low')
  await userEvent.clear(form().getByLabelText('Ticket title'))
  await userEvent.type(form().getByLabelText('Ticket title'), '  Laptop still dead  ')
  await userEvent.click(form().getByRole('button', { name: 'Save changes' }))
  expect(await form().findByText('Ticket saved.')).toBeVisible()
  expect(patches().map((c) => c.body)).toEqual([{ title: 'Laptop still dead', priority: 'low' }])
  expect(await screen.findByRole('heading', { level: 1, name: 'Laptop still dead' })).toBeVisible()
  await waitFor(() => expect(within(screen.getByRole('region', { name: 'Details' })).getByText('low')).toBeVisible())
})

test('nothing is sent when no field changed', async () => {
  await open()
  await userEvent.click(form().getByRole('button', { name: 'Save changes' }))
  expect(form().getByText('Nothing to save: no field was changed.')).toBeVisible()
  expect(patches()).toHaveLength(0)
})

test('too short or empty fields are refused before sending', async () => {
  await open()
  await userEvent.clear(form().getByLabelText('Ticket title'))
  await userEvent.type(form().getByLabelText('Ticket title'), 'ab')
  await userEvent.clear(form().getByLabelText('Ticket description'))
  await userEvent.click(form().getByRole('button', { name: 'Save changes' }))
  expect(form().getByText('Title needs at least 3 characters.')).toBeVisible()
  expect(form().getByText('Description is required.')).toBeVisible()
  expect(form().getByLabelText('Ticket title')).toHaveAttribute('aria-invalid', 'true')
  expect(patches()).toHaveLength(0)
})

test('server field errors and other failures are shown', async () => {
  api.on('PATCH /tickets/7', () => problem(422, 'Check the listed fields.', [{ field: 'title', message: 'Title is taken' }]))
  await open()
  await userEvent.type(form().getByLabelText('Ticket title'), '!')
  await userEvent.click(form().getByRole('button', { name: 'Save changes' }))
  expect(await form().findByText('Title is taken')).toBeVisible()
  api.on('PATCH /tickets/7', () => problem(403, 'You can only use your own tickets.'))
  await userEvent.click(form().getByRole('button', { name: 'Save changes' }))
  expect(await form().findByRole('alert')).toHaveTextContent('You can only use your own tickets.')
  expect(screen.queryByText('Ticket saved.')).toBeNull()
})
