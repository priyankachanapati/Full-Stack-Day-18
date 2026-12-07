// Day 17 Mini-Project 2: similar resolved tickets on the detail page and the knowledge search page.
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from '../App'
import { getSimilarTickets, searchKnowledge } from '../services/knowledgeService'
import { installFakeApi, json, problem } from '../test/fakeApi'
import type { SimilarTicket } from '../types/ticket'

let api: ReturnType<typeof installFakeApi>

beforeEach(() => {
  api = installFakeApi()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  window.location.hash = ''
})

const suggestion = (changes: Partial<SimilarTicket>): SimilarTicket => ({
  ticket_id: 21,
  title: 'VPN drops every hour',
  status: 'resolved',
  priority: 'high',
  category: 'network',
  score: 0.8234,
  resolution: 'Updated the VPN client to 5.2.',
  ...changes,
})
const three = [
  suggestion({}),
  suggestion({ ticket_id: 22, title: 'VPN disconnects at home', status: 'closed', score: 0.71, resolution: null }),
  suggestion({ ticket_id: 23, title: 'Remote desktop freezes', score: 0.402 }),
]

test('the ticket page shows the 3 most similar resolved tickets with their scores', async () => {
  api.on('GET /tickets/7/similar', () => json({ query_ticket_id: 7, model: 'all-MiniLM-L6-v2', items: three }))
  window.location.hash = '#/tickets/7'
  render(<App />)
  const panel = await screen.findByRole('region', { name: 'Similar resolved tickets' })
  const items = await within(panel).findAllByRole('listitem')
  expect(items).toHaveLength(3)
  expect(within(items[0]!).getByRole('link', { name: 'VPN drops every hour' })).toHaveAttribute('href', '#/tickets/21')
  expect(within(items[0]!).getByText('Similarity 82%')).toBeInTheDocument()
  expect(within(items[0]!).getByRole('meter', { name: 'Similarity 82%' })).toHaveAttribute('value', '0.8234')
  expect(within(items[0]!).getByText(/Updated the VPN client/)).toBeInTheDocument()
  expect(within(items[1]!).getByText(/^closed$/i)).toBeInTheDocument()
  expect(within(items[1]!).getByText('No resolution note.')).toBeInTheDocument()
  expect(api.calls.some((c) => c.path === '/tickets/7/similar?limit=3')).toBe(true)
})

test('the ticket page says when there is nothing similar yet', async () => {
  window.location.hash = '#/tickets/7'
  render(<App />)
  const panel = await screen.findByRole('region', { name: 'Similar resolved tickets' })
  expect(await within(panel).findByText('No similar resolved tickets yet.')).toBeInTheDocument()
})

test('an unavailable knowledge base shows the message and can be retried', async () => {
  api.on('GET /tickets/7/similar', () => problem(503, 'The knowledge base is not available right now. Try again later.'))
  window.location.hash = '#/tickets/7'
  render(<App />)
  const panel = await screen.findByRole('region', { name: 'Similar resolved tickets' })
  expect(await within(panel).findByText(/knowledge base is not available/)).toBeInTheDocument()
  api.on('GET /tickets/7/similar', () => json({ query_ticket_id: 7, model: 'm', items: three }))
  await userEvent.click(within(panel).getByRole('button', { name: 'Retry' }))
  expect(await within(panel).findAllByRole('listitem')).toHaveLength(3)
})

test('the knowledge page searches by description and shows the suggestions', async () => {
  api.on('GET /knowledge/search', () => json({ query_ticket_id: null, model: 'all-MiniLM-L6-v2', items: three }))
  window.location.hash = '#/knowledge'
  render(<App />)
  await userEvent.type(await screen.findByLabelText('Describe the problem'), 'my vpn keeps dropping')
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
  const results = screen.getByRole('region', { name: 'Suggestions' })
  expect(await within(results).findAllByRole('listitem')).toHaveLength(3)
  expect(within(results).getByText('Model: all-MiniLM-L6-v2')).toBeInTheDocument()
  expect(api.calls.some((c) => c.path === '/knowledge/search?q=my+vpn+keeps+dropping&limit=3')).toBe(true)
})

test('the knowledge page asks for at least 3 characters before searching', async () => {
  window.location.hash = '#/knowledge'
  render(<App />)
  await userEvent.type(await screen.findByLabelText('Describe the problem'), ' a ')
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(screen.getByText('Enter at least 3 characters.')).toBeInTheDocument()
  expect(api.calls.some((c) => c.path.startsWith('/knowledge/search'))).toBe(false)
})

test('the knowledge page shows no-match and error states', async () => {
  window.location.hash = '#/knowledge'
  render(<App />)
  await userEvent.type(await screen.findByLabelText('Describe the problem'), 'nothing like this')
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(await screen.findByText('No resolved tickets match yet.')).toBeInTheDocument()
  api.on('GET /knowledge/search', () => problem(503, 'The knowledge base is not available right now. Try again later.'))
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
  await waitFor(() => expect(screen.getByText(/knowledge base is not available/)).toBeInTheDocument())
})

test('the navigation links to the knowledge page', async () => {
  render(<App />)
  expect(await screen.findByRole('link', { name: 'Knowledge base' })).toHaveAttribute('href', '#/knowledge')
})

test('the service refuses a ticket id that is not an integer', () => {
  expect(() => getSimilarTickets(1.5)).toThrow('Ticket id must be an integer')
  expect(searchKnowledge).toBeTypeOf('function')
})
