import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import DocumentSummary from './DocumentSummary'
import { advanceSummaryTask, getSummaryTask, sendChat } from '../../services/ai.service'
import { documentStatus } from '../../services/document.service'

vi.mock('../../services/ai.service', () => ({ sendChat: vi.fn(), advanceSummaryTask: vi.fn(), getSummaryTask: vi.fn(), sendChatFeedback: vi.fn(), chatErrorMessage: () => 'Không đọc đủ nguồn.' }))
vi.mock('../../services/document.service', () => ({ documentStatus: vi.fn() }))
const scope = { course_id: 'course', session_id: 'session' }
const result = { status: 'ANSWERED', mode: 'summary', answer: 'Bản tổng hợp nội dung học liệu.',
  citations: [{ label: 1, document_id: 'doc', version_id: 'version', page_number: 2, document_title: 'Triết học' }],
  coverage: { method: 'coherent_summary_v1', page_start: 2, page_end: 3, document_pages: 12, chunks_scanned: 4, whole_document: false } }
const pending = { id: 'job', status: 'PENDING', progress: { phase: 'map', blocks_read: 0, blocks_total: 4, steps: 0 } }

it('sends the selected Base profile when starting a summary', async () => {
  render(<DocumentSummary scope={scope} documentId="doc" modelProfile="base_rag" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button',{name:'Gửi yêu cầu tóm tắt',exact:true}))
  await waitFor(()=>expect(sendChat).toHaveBeenCalled())
  expect(sendChat.mock.calls[0][0].model_profile).toBe('base_rag')
})
beforeEach(() => {
  documentStatus.mockReset(); documentStatus.mockResolvedValue({ document_id: 'doc', version_id: 'version', published_version_id: 'version', page_count: 12 })
  sendChat.mockReset(); advanceSummaryTask.mockReset(); getSummaryTask.mockReset()
  vi.stubGlobal('crypto', { randomUUID: () => 'summary-request' })
  sendChat.mockResolvedValue(pending)
  advanceSummaryTask.mockResolvedValue({ id: 'job', status: 'COMPLETED', result })
  getSummaryTask.mockResolvedValue(pending)
})

it('submits an explicit document and page range without conversation history', async () => {
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByLabelText('Từ trang PDF')).toBeEnabled())
  await userEvent.clear(screen.getByLabelText('Từ trang PDF'))
  await userEvent.type(screen.getByLabelText('Từ trang PDF'), '2')
  await userEvent.clear(screen.getByLabelText('Đến trang PDF'))
  await userEvent.type(screen.getByLabelText('Đến trang PDF'), '3')
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  expect(await screen.findByText(/4 đoạn đã đọc/)).toHaveTextContent('Phạm vi đã chọn')
  expect(sendChat.mock.calls[0][0]).toEqual({ ...scope, document_ids: ['doc'], mode: 'summary',
    question: 'Tóm tắt nội dung học liệu theo phạm vi trang.', page_start: 2, page_end: 3, summary_request_id: 'summary-request' })
  expect(advanceSummaryTask).toHaveBeenCalledWith('job', expect.anything())
  expect(screen.getByRole('button', { name: 'Nguồn trong phạm vi tóm tắt (1)' })).toBeVisible()
})

it('sends the explicit end page for full document selection and displays actual returned coverage', async () => {
  advanceSummaryTask.mockResolvedValue({ id: 'job', status: 'COMPLETED', result: { ...result, coverage: { ...result.coverage, page_start: 1, page_end: 12, whole_document: true } } })
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  expect(await screen.findByText(/Toàn tài liệu/)).toBeVisible()
  expect(sendChat.mock.calls[0][0]).toHaveProperty('page_end', 12)
})

it('does not expose a stale result after unmount or show failed output as a summary', async () => {
  let finish
  sendChat.mockImplementation(() => new Promise(resolve => { finish = resolve }))
  const { unmount } = render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  await waitFor(() => expect(sendChat).toHaveBeenCalledOnce())
  const signal = sendChat.mock.calls[0][1].signal
  unmount()
  expect(signal.aborted).toBe(true)
  await act(async () => finish(pending))
  expect(screen.queryByText(/Bản tổng hợp nội dung/)).not.toBeInTheDocument()
})

it('shows an error and allows retry without inventing coverage', async () => {
  sendChat.mockRejectedValueOnce(new Error('incomplete'))
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Không đọc đủ nguồn.')
  expect(screen.queryByText(/đoạn đã đọc/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true })).toBeEnabled()
})

it('does not show partial summaries and completes multiple phases before showing the result', async () => {
  advanceSummaryTask.mockResolvedValueOnce({ ...pending, progress: { phase: 'reduce', blocks_read: 4, blocks_total: 4, steps: 1 } })
    .mockResolvedValueOnce({ id: 'job', status: 'COMPLETED', result })
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  expect(await screen.findByText(/4 đoạn đã đọc/)).toBeVisible()
  expect(advanceSummaryTask).toHaveBeenCalledTimes(2)
})

it('resumes the same job after a network error without creating another task', async () => {
  advanceSummaryTask.mockRejectedValueOnce({ status: 504 })
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Tiến độ đã được lưu')
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  await screen.findByText(/4 đoạn đã đọc/)
  expect(sendChat).toHaveBeenCalledTimes(1)
  expect(getSummaryTask).toHaveBeenCalledWith('job', expect.anything())
})

it('stops advancing on quota denial and resumes the saved job only after explicit retry', async () => {
  advanceSummaryTask.mockRejectedValueOnce({ status: 429, data: { code: 'AI_QUOTA_EXCEEDED' } })
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  await screen.findByRole('alert')
  expect(advanceSummaryTask).toHaveBeenCalledTimes(1)
  expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true })).toBeEnabled()
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  await screen.findByText(/4 đoạn đã đọc/)
  expect(sendChat).toHaveBeenCalledTimes(1)
  expect(getSummaryTask).toHaveBeenCalledWith('job', expect.anything())
})

it('reads a completed job after disconnection without another model step', async () => {
  advanceSummaryTask.mockRejectedValueOnce({ status: 0 })
  getSummaryTask.mockResolvedValueOnce({ id: 'job', status: 'COMPLETED', result })
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  await screen.findByRole('alert')
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  await screen.findByText(/4 đoạn đã đọc/)
  expect(sendChat).toHaveBeenCalledTimes(1)
  expect(advanceSummaryTask).toHaveBeenCalledTimes(1)
})

it('does not describe a policy denial as a recoverable connection problem', async () => {
  advanceSummaryTask.mockRejectedValueOnce({ status: 403, data: { code: 'AI_NOT_ALLOWED' } })
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  expect(await screen.findByRole('alert')).not.toHaveTextContent('Tiến độ đã được lưu')
  expect(screen.queryByText(/4 đoạn đã đọc/)).not.toBeInTheDocument()
})

it('does not present an old extractive response as a coherent summary', async () => {
  advanceSummaryTask.mockResolvedValue({ id: 'job', status: 'COMPLETED', result: { ...result, coverage: { ...result.coverage, method: 'extractive_page_balanced_v1' } } })
  render(<DocumentSummary scope={scope} documentId="doc" onClose={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt', exact: true }))
  await screen.findByRole('alert')
  expect(screen.queryByText(/4 đoạn đã đọc/)).not.toBeInTheDocument()
})

it.each([
  ['0', '3', 'Số trang phải là số nguyên lớn hơn 0.'],
  ['-1', '3', 'Số trang phải là số nguyên lớn hơn 0.'],
  ['1.5', '3', 'Số trang phải là số nguyên lớn hơn 0.'],
  ['', '3', 'Vui lòng nhập số trang.'],
  ['1', '', 'Vui lòng nhập số trang.'],
  ['1', '0', 'Số trang phải là số nguyên lớn hơn 0.'],
  ['1', '13', 'Học liệu chỉ có 12 trang PDF.'],
  ['13', '13', 'Học liệu chỉ có 12 trang PDF.'],
  ['5', '2', 'Trang cuối phải lớn hơn hoặc bằng trang đầu.'],
])('blocks invalid PDF pages %s–%s before any AI request', async (first, last, message) => {
  render(<DocumentSummary scope={scope} documentId="doc" />)
  const start = screen.getByLabelText('Từ trang PDF'), end = screen.getByLabelText('Đến trang PDF')
  await waitFor(() => expect(start).toBeEnabled())
  await userEvent.clear(start)
  if (first) await userEvent.type(start, first)
  await userEvent.clear(end)
  if (last) await userEvent.type(end, last)
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' }))
  expect(screen.getAllByRole('alert').some(alert => alert.textContent === message)).toBe(true)
  expect(start.matches('[aria-invalid="true"]') || end.matches('[aria-invalid="true"]')).toBe(true)
  expect(sendChat).not.toHaveBeenCalled()
  expect(advanceSummaryTask).not.toHaveBeenCalled()
})

it('defaults to at most twenty pages and allows a single last page after correcting a range error', async () => {
  documentStatus.mockResolvedValue({ document_id: 'doc', version_id: 'version', published_version_id: 'version', page_count: 40 })
  render(<DocumentSummary scope={scope} documentId="doc" />)
  const start = screen.getByLabelText('Từ trang PDF'), end = screen.getByLabelText('Đến trang PDF')
  await waitFor(() => expect(end).toHaveValue(20))
  await userEvent.clear(end); await userEvent.type(end, '21')
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' }))
  expect(screen.getByRole('alert')).toHaveTextContent('tối đa 20 trang')
  expect(sendChat).not.toHaveBeenCalled()
  await userEvent.clear(start); await userEvent.type(start, '40')
  await userEvent.clear(end); await userEvent.type(end, '40')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' }))
  await waitFor(() => expect(sendChat).toHaveBeenCalledOnce())
  expect(sendChat.mock.calls[0][0]).toMatchObject({ page_start: 40, page_end: 40 })
})

it('reads the published PDF page count rather than the newer draft version', async () => {
  documentStatus.mockResolvedValueOnce({ document_id: 'doc', version_id: 'draft', published_version_id: 'published', page_count: 30 })
    .mockResolvedValueOnce({ document_id: 'doc', version_id: 'published', published_version_id: 'published', page_count: 8 })
  render(<DocumentSummary scope={scope} documentId="doc" documentVersion="draft" />)
  await waitFor(() => expect(screen.getByLabelText('Đến trang PDF')).toHaveValue(8))
  expect(documentStatus).toHaveBeenNthCalledWith(1, 'doc', '', expect.any(AbortSignal))
  expect(documentStatus).toHaveBeenNthCalledWith(2, 'doc', 'published', expect.any(AbortSignal))
  expect(screen.getByLabelText('Đến trang PDF')).toHaveAttribute('max', '8')
})

it('keeps generation disabled until valid published metadata can be loaded and supports retry', async () => {
  documentStatus.mockRejectedValueOnce(new Error('Offline'))
  render(<DocumentSummary scope={scope} documentId="doc" />)
  await screen.findByRole('alert')
  expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeDisabled()
  expect(sendChat).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Tải lại thông tin học liệu' }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  expect(screen.getByLabelText('Đến trang PDF')).toHaveValue(12)
  expect(sendChat).not.toHaveBeenCalled()
})

it.each([
  { document_id: 'other', version_id: 'v', published_version_id: 'v', page_count: 12 },
  { document_id: 'doc', version_id: 'v', published_version_id: null, page_count: 12 },
  { document_id: 'doc', version_id: 'v', published_version_id: 'v', page_count: 0 },
])('rejects missing or mismatched published metadata %#', async status => {
  documentStatus.mockResolvedValue(status)
  render(<DocumentSummary scope={scope} documentId="doc" />)
  await screen.findByRole('alert')
  expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeDisabled()
  expect(sendChat).not.toHaveBeenCalled()
})
