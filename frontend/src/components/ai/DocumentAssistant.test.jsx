import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import SessionAssistant from './SessionAssistant'
import { listConversations, createConversation, getConversation, deleteConversation, sendChat, sendChatFeedback, advanceSummaryTask, getSummaryTask } from '../../services/ai.service'
import { clearTopToasts } from '../../utils/topToast'
import { documentStatus } from '../../services/document.service'

vi.mock('../../services/ai-models.service', () => ({ getAIModels: vi.fn().mockResolvedValue({ models: [
  { profile: 'tuned_rag', name: 'Ayo-Noob-1.0', available: true },
  { profile: 'base_rag', name: 'Qwen2.5 7B NF4', available: true },
] }) }))
vi.mock('../../services/ai.service', () => ({ listConversations: vi.fn(), createConversation: vi.fn(),
  getConversation: vi.fn(), deleteConversation: vi.fn(), sendChat: vi.fn(), sendChatFeedback: vi.fn(), advanceSummaryTask: vi.fn(), getSummaryTask: vi.fn(), chatErrorMessage: () => 'Không thể tải hội thoại.' }))
vi.mock('../../services/document.service', () => ({ documentStatus: vi.fn() }))
const scope = { course_id: 'course', classroom_id: 'room', session_id: 'lesson' }
const result = { request_id: 'answer', conversation_id: 'conv', turn_id: 'turn', status: 'ANSWERED', answer: 'Đáp án đã lưu [1]',
  citations: [{ label: 1, document_id: 'doc', version_id: 'v', page_number: 1, document_title: 'PDF', excerpt: 'Nguồn' }], rating: 'LIKE', timing: {total_ms: 65000} }
const detail = { id: 'conv', title: 'Câu hỏi cũ', turns: [{ id: 'turn', position: 1, question: 'Câu hỏi cũ', created_at: '2026-10-27T18:45:00Z', status: 'COMPLETED', result }], next_before: null }
beforeEach(() => {
  documentStatus.mockReset(); documentStatus.mockResolvedValue({ document_id: 'doc', version_id: 'v', published_version_id: 'v', page_count: 12 })
  advanceSummaryTask.mockReset(); getSummaryTask.mockReset()
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  vi.stubGlobal('crypto', { randomUUID: vi.fn(() => 'message-uuid') })
  listConversations.mockReset(); listConversations.mockResolvedValue({ results: [], next_cursor: null })
  getConversation.mockReset(); getConversation.mockResolvedValue(detail)
  deleteConversation.mockReset(); deleteConversation.mockResolvedValue(null)
  clearTopToasts()
  createConversation.mockReset(); createConversation.mockResolvedValue({ id: 'new-conv' })
  sendChat.mockReset(); sendChat.mockResolvedValue({ ...result, conversation_id: 'new-conv', turn_id: 'new-turn', request_id: 'new-answer' })
  sendChatFeedback.mockReset(); sendChatFeedback.mockImplementation(async (_id, rating) => ({ rating }))
})

it('switches the composer to summary pages through the mode selector and restores the chat draft', async () => {
  render(<SessionAssistant scope={scope} documentId="doc" documentVersion="v" />)
  const input = await screen.findByRole('textbox', { name: 'Câu hỏi cho ayo' })
  await waitFor(() => expect(input).toBeEnabled())
  await userEvent.type(input, 'Câu hỏi đang soạn')
  expect(screen.queryByRole('button', { name: 'Tóm tắt học liệu' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('combobox', { name: 'Chế độ' }))
  await userEvent.click(screen.getByRole('option', { name: /Tóm tắt học liệu/ }))
  expect(await screen.findByLabelText('Từ trang PDF')).toBeVisible()
  expect(screen.getByRole('combobox', { name: 'Chế độ' })).toHaveFocus()
  expect(screen.getByLabelText('Đến trang PDF')).toBeVisible()
  expect(screen.queryByRole('textbox', { name: 'Câu hỏi cho ayo' })).not.toBeInTheDocument()
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  expect(screen.getByLabelText('Đến trang PDF')).toHaveValue(12)
  expect(sendChat).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('combobox', { name: 'Chế độ' }))
  await userEvent.click(screen.getByRole('option', { name: /Theo học liệu/ }))
  expect(screen.getByRole('textbox', { name: 'Câu hỏi cho ayo' })).toHaveValue('Câu hỏi đang soạn')
  expect(screen.getByRole('combobox', { name: 'Chế độ' })).toHaveFocus()
})

it('summarizes with the selected model and opens citations without creating a chat conversation', async () => {
  const onOpenCitation = vi.fn()
  sendChat.mockResolvedValue({ id: 'summary-job', status: 'PENDING' })
  advanceSummaryTask.mockResolvedValue({ id: 'summary-job', status: 'COMPLETED', result: { ...result, mode: 'summary',
    coverage: { method: 'coherent_summary_v1', page_start: 1, page_end: 12, document_pages: 12, chunks_scanned: 24, whole_document: true } } })
  render(<SessionAssistant scope={scope} documentId="doc" documentVersion="v" onOpenCitation={onOpenCitation} />)
  await waitFor(() => expect(screen.getByRole('combobox', { name: 'Mô hình AI' })).toBeEnabled())
  await userEvent.click(screen.getByRole('combobox', { name: 'Mô hình AI' }))
  await userEvent.click(screen.getByRole('option', { name: /Qwen2.5 7B NF4/ }))
  await userEvent.click(screen.getByRole('combobox', { name: 'Chế độ' }))
  await userEvent.click(screen.getByRole('option', { name: /Tóm tắt học liệu/ }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Gửi yêu cầu tóm tắt' }))
  expect(await screen.findByText(/24 đoạn đã đọc/)).toBeVisible()
  expect(sendChat.mock.calls[0][0]).toMatchObject({ ...scope, model_profile: 'base_rag', mode: 'summary', document_ids: ['doc'], page_start: 1, page_end: 12 })
  expect(sendChat.mock.calls[0][0]).not.toHaveProperty('conversation_id')
  expect(createConversation).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Nguồn trong phạm vi tóm tắt (1)' }))
  await userEvent.click(screen.getByRole('button', { name: /\[1\] PDF/ }))
  expect(onOpenCitation).toHaveBeenCalledWith(result.citations[0])
})

it('keeps the summary panel mounted and preserves page range when switching models', async () => {
  render(<SessionAssistant scope={scope} documentId="doc" documentVersion="v" />)
  await waitFor(() => expect(screen.getByRole('combobox', { name: 'Chế độ' })).toBeEnabled())
  await userEvent.click(screen.getByRole('combobox', { name: 'Chế độ' }))
  await userEvent.click(screen.getByRole('option', { name: /Tóm tắt học liệu/ }))
  const end = await screen.findByLabelText('Đến trang PDF')
  await waitFor(() => expect(end).toHaveValue(12))
  await userEvent.clear(end)
  await userEvent.type(end, '5')
  const panel = screen.getByLabelText('Tóm tắt nội dung học liệu')
  const callsBefore = documentStatus.mock.calls.length

  await userEvent.click(screen.getByRole('combobox', { name: 'Mô hình AI' }))
  await userEvent.click(screen.getByRole('option', { name: /Qwen2.5 7B NF4/ }))

  expect(screen.getByLabelText('Tóm tắt nội dung học liệu')).toBe(panel)
  expect(screen.getByLabelText('Đến trang PDF')).toHaveValue(5)
  expect(documentStatus.mock.calls.length).toBe(callsBefore)
})

it('restores the latest server conversation and its saved feedback', async () => {
  listConversations.mockResolvedValue({ results: [{ id: 'conv', title: 'Câu hỏi cũ' }], next_cursor: null })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  expect(await screen.findByText('Câu hỏi cũ')).toBeVisible()
  expect(await screen.findByRole('button', { name: 'Thích câu trả lời' })).toHaveAttribute('aria-pressed', 'true')
  expect(document.querySelector('.ai-user-turn time')).toHaveAttribute('datetime', '2026-10-27T18:45:00Z')
  expect(document.querySelector('.ai-user-turn time').textContent).toMatch(/^\d{2}:\d{2}$/)
  expect(screen.getByText('Phản hồi trong 1 phút 05 giây')).toBeVisible()
  expect(getConversation).toHaveBeenCalledWith('conv', expect.anything())
  expect(listConversations.mock.calls[0][0]).toEqual({ ...scope, document_id: 'doc' })
})

it('creates a session lazily and sends stable IDs with document-only scope', async () => {
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Câu hỏi cho ayo' })).toBeEnabled())
  expect(createConversation).not.toHaveBeenCalled()
  await userEvent.type(screen.getByRole('textbox', { name: 'Câu hỏi cho ayo' }), 'Câu hỏi mới{Enter}')
  expect(await screen.findByRole('button', { name: 'Trích dẫn [1]' })).toBeVisible()
  expect(createConversation.mock.calls[0][0]).toEqual({ ...scope, document_id: 'doc' })
  expect(sendChat.mock.calls[0][0]).toEqual({ ...scope, document_ids: ['doc'], conversation_id: 'new-conv',
    client_message_id: 'message-uuid', question: 'Câu hỏi mới', mode: 'qa' })
})

it('new chat clears the view without deleting the previous session and history can reopen it', async () => {
  listConversations.mockResolvedValue({ results: [{ id: 'conv', title: 'Câu hỏi cũ' }], next_cursor: null })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await screen.findByText('Câu hỏi cũ')
  await userEvent.click(screen.getByRole('button', { name: 'Chat mới' }))
  expect(screen.queryByText('Câu hỏi cũ')).not.toBeInTheDocument()
  expect(createConversation).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Lịch sử' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Mở phiên Câu hỏi cũ' }))
  expect(await screen.findByText('Câu hỏi cũ')).toBeVisible()
})

it('does not render a late answer into a new chat', async () => {
  let finish
  sendChat.mockImplementation(() => new Promise(resolve => { finish = resolve }))
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Câu hỏi cho ayo' })).toBeEnabled())
  await userEvent.type(screen.getByRole('textbox', { name: 'Câu hỏi cho ayo' }), 'Lượt đang chạy{Enter}')
  await waitFor(() => expect(sendChat).toHaveBeenCalled())
  await userEvent.click(screen.getByRole('button', { name: 'Chat mới' }))
  await act(async () => finish(result))
  expect(screen.queryByText('Lượt đang chạy')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Trích dẫn [1]' })).not.toBeInTheDocument()
})

it('changing documents loads the new scope without leaking old turns', async () => {
  listConversations.mockResolvedValueOnce({ results: [{ id: 'conv' }], next_cursor: null })
  const { rerender } = render(<SessionAssistant scope={scope} documentId="doc" />)
  await screen.findByText('Câu hỏi cũ')
  rerender(<SessionAssistant scope={scope} documentId="other-doc" />)
  await waitFor(() => expect(listConversations).toHaveBeenLastCalledWith({ ...scope, document_id: 'other-doc' }, expect.anything()))
  expect(screen.queryByText('Câu hỏi cũ')).not.toBeInTheDocument()
})

it('keeps a new reply last when loading older turns', async () => {
  listConversations.mockResolvedValue({ results: [{ id: 'conv' }] })
  getConversation.mockResolvedValueOnce({ ...detail, turns: [{ ...detail.turns[0], position: 21 }], next_before: 21 })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await screen.findByText('Câu hỏi cũ')
  await userEvent.type(screen.getByRole('textbox'), 'Lượt mới nhất{Enter}')
  await waitFor(() => expect(screen.getByRole('textbox')).toBeEnabled())
  getConversation.mockResolvedValueOnce({ ...detail, turns: [{ ...detail.turns[0], id: 'older', position: 1, question: 'Lượt đầu tiên' }], next_before: null })
  await userEvent.click(screen.getByRole('button', { name: 'Xem các lượt trước' }))
  await screen.findByText('Lượt đầu tiên')
  expect([...document.querySelectorAll('.ai-user-message')].map(row => row.textContent)).toEqual(['Lượt đầu tiên', 'Câu hỏi cũ', 'Lượt mới nhất'])
})

it('retries an uncertain network outcome with the original idempotency key', async () => {
  sendChat.mockRejectedValueOnce({ status: 0 })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await waitFor(() => expect(screen.getByRole('textbox')).toBeEnabled())
  await userEvent.type(screen.getByRole('textbox'), 'Đừng tạo lượt trùng{Enter}')
  await userEvent.click(await screen.findByRole('button', { name: 'Kiểm tra lại lượt hỏi' }))
  await screen.findByRole('button', { name: 'Trích dẫn [1]' })
  expect(sendChat).toHaveBeenCalledTimes(2)
  expect(sendChat.mock.calls[1][0]).toEqual(sendChat.mock.calls[0][0])
  expect(document.querySelectorAll('.ai-user-message')).toHaveLength(1)
})

it('does not leave older-history pagination stuck if a question is sent while loading it', async () => {
  let finishOlder
  listConversations.mockResolvedValue({ results: [{ id: 'conv' }] })
  getConversation.mockResolvedValueOnce({ ...detail, next_before: 21 })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await screen.findByText('Câu hỏi cũ')
  getConversation.mockImplementationOnce(() => new Promise(resolve => { finishOlder = resolve }))
  await userEvent.click(screen.getByRole('button', { name: 'Xem các lượt trước' }))
  await userEvent.type(screen.getByRole('textbox'), 'Câu hỏi tiếp{Enter}')
  await waitFor(() => expect(sendChat).toHaveBeenCalled())
  await act(async () => finishOlder({ ...detail, turns: [], next_before: null }))
  expect(screen.getByRole('button', { name: 'Xem các lượt trước' })).toBeEnabled()
})

it('anchors history to its icon and supports outside dismissal and Escape with focus restoration', async () => {
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await waitFor(() => expect(screen.getByRole('textbox')).toBeEnabled())
  const trigger = screen.getByRole('button', { name: 'Lịch sử', exact: true })
  await userEvent.click(trigger)
  const dialog = screen.getByRole('dialog', { name: 'Lịch sử chat' })
  expect(dialog.parentElement).toContainElement(trigger)
  await userEvent.keyboard('{Escape}')
  expect(trigger).toHaveFocus()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(dialog).toBeInTheDocument()
  await waitFor(() => expect(dialog).not.toBeInTheDocument())
  await userEvent.click(trigger)
  await userEvent.click(screen.getByRole('textbox'))
  expect(trigger).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

it('shows followups without sending automatically and uses the same conversation when clicked', async () => {
  let sequence = 0
  vi.stubGlobal('crypto', { randomUUID: () => `message-${++sequence}` })
  const followup = 'Giải thích rõ hơn nội dung vừa nêu trong học liệu.'
  sendChat.mockResolvedValue({ ...result, suggested_questions: [followup, 'Tóm lược các ý chính vừa nêu trong học liệu.'] })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await waitFor(() => expect(screen.getByRole('textbox')).toBeEnabled())
  await userEvent.type(screen.getByRole('textbox'), 'Triết học là gì?{Enter}')
  const button = await screen.findByRole('button', { name: followup })
  expect(sendChat).toHaveBeenCalledTimes(1)
  await userEvent.click(button)
  await waitFor(() => expect(sendChat).toHaveBeenCalledTimes(2))
  expect(sendChat.mock.calls[1][0]).toEqual({ ...scope, document_ids: ['doc'], conversation_id: 'new-conv',
    client_message_id: 'message-2', question: followup, mode: 'qa' })
  expect(createConversation).toHaveBeenCalledTimes(1)
})

it('prevents rapid duplicate followup sends and keeps the selected turn retryable', async () => {
  const followup = 'Giải thích rõ hơn nội dung vừa nêu trong học liệu.'
  listConversations.mockResolvedValue({ results: [{ id: 'conv' }] })
  getConversation.mockResolvedValue({ ...detail, turns: [{ ...detail.turns[0], result: { ...result, suggested_questions: [followup] } }] })
  let finish
  sendChat.mockImplementation(() => new Promise(resolve => { finish = resolve }))
  render(<SessionAssistant scope={scope} documentId="doc" />)
  const button = await screen.findByRole('button', { name: followup })
  act(() => { fireEvent.click(button); fireEvent.click(button) })
  await waitFor(() => expect(sendChat).toHaveBeenCalledTimes(1))
  expect(screen.getByRole('textbox')).toBeDisabled()
  expect(sendChat.mock.calls[0][0].conversation_id).toBe('conv')
  await act(async () => finish({ ...result, turn_id: 'next-turn' }))
})

it('ignores malformed suggestions without losing the valid answer', async () => {
  listConversations.mockResolvedValue({ results: [{ id: 'conv' }] })
  getConversation.mockResolvedValue({ ...detail, turns: [{ ...detail.turns[0], result: { ...result,
    suggested_questions: [null, { text: 'Not a string' }, 'x'.repeat(241)] } }] })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  expect(await screen.findByRole('button', { name: 'Trích dẫn [1]' })).toBeVisible()
  expect(screen.queryByRole('group', { name: 'Câu hỏi tiếp theo' })).not.toBeInTheDocument()
})

it('does not carry suggestions to a new conversation or another document', async () => {
  const followup = 'Tóm lược các ý chính vừa nêu trong học liệu.'
  listConversations.mockResolvedValueOnce({ results: [{ id: 'conv' }] })
  getConversation.mockResolvedValue({ ...detail, turns: [{ ...detail.turns[0], result: { ...result, suggested_questions: [followup] } }] })
  const { rerender } = render(<SessionAssistant scope={scope} documentId="doc" />)
  await screen.findByRole('button', { name: followup })
  await userEvent.click(screen.getByRole('button', { name: 'Chat mới' }))
  expect(screen.queryByRole('button', { name: followup })).not.toBeInTheDocument()
  rerender(<SessionAssistant scope={scope} documentId="other-doc" />)
  await waitFor(() => expect(listConversations).toHaveBeenLastCalledWith({ ...scope, document_id: 'other-doc' }, expect.anything()))
  expect(screen.queryByRole('button', { name: followup })).not.toBeInTheDocument()
  expect(sendChat).not.toHaveBeenCalled()
})

it('blocks composition while a restored turn is pending', async () => {
  listConversations.mockResolvedValue({ results: [{ id: 'conv' }] })
  getConversation.mockResolvedValue({ ...detail, turns: [{ ...detail.turns[0], status: 'PENDING', result: null }] })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await screen.findByText('Câu hỏi cũ')
  expect(screen.getByRole('textbox')).toBeDisabled()
  expect(screen.queryByRole('group', { name: 'Câu hỏi tiếp theo' })).not.toBeInTheDocument()
})

it('defaults to course materials and supports explicit opt-in general knowledge mode without course citations', async () => {
  sendChat.mockResolvedValueOnce({
    request_id: 'gen-1',
    status: 'ANSWERED',
    mode: 'general',
    knowledge_source: 'general',
    answer: 'Độ phức tạp O(n log n) phổ biến ở các thuật toán chia để trị.',
    citations: [],
    timing: { total_ms: 1200 },
  })
  render(<SessionAssistant scope={scope} documentId="doc" />)
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Câu hỏi cho ayo' })).toBeEnabled())
  const source = screen.getByRole('combobox', { name: 'Chế độ' })
  const model = screen.getByRole('combobox', { name: 'Mô hình AI' })
  expect(model).toHaveTextContent('Ayo-Noob-1.0')
  await userEvent.click(model)
  await userEvent.click(screen.getByRole('option', { name: 'Qwen2.5 7B NF4', exact: true }))
  expect(model).toHaveTextContent('Qwen2.5 7B NF4')
  expect(sendChat).not.toHaveBeenCalled()
  expect(source).toHaveTextContent('Theo học liệu')
  expect(screen.getByText('Ayo có thể sai - Hãy đối chiếu với học liệu')).toBeVisible()
  await userEvent.click(source)
  expect(screen.getByRole('option', { name: 'Theo học liệu', exact: true })).toHaveAccessibleDescription('Trả lời theo tài liệu, kèm nguồn.')
  await userEvent.click(screen.getByRole('option', { name: 'Kiến thức tổng quát', exact: true }))
  expect(source).toHaveTextContent('Kiến thức tổng quát')
  expect(source).not.toHaveTextContent('Giải thích bằng kiến thức nền.')
  expect(screen.getByText('Ayo có thể sai - Hãy đối chiếu với học liệu')).toBeVisible()
  await userEvent.type(screen.getByRole('textbox', { name: 'Câu hỏi cho ayo' }), 'O(n log n) là gì?{Enter}')
  expect(await screen.findByText('Kiến thức tổng quát · Không trích dẫn từ học liệu khóa học')).toBeVisible()
  expect(createConversation).toHaveBeenCalled()
  expect(sendChat.mock.calls[0][0]).toMatchObject({ ...scope, document_ids: ['doc'], conversation_id: 'new-conv',
    model_profile: 'base_rag', question: 'O(n log n) là gì?', mode: 'general' })
  expect(sendChat.mock.calls[0][0].client_message_id).toBeTruthy()
  expect(screen.queryByText(/Nguồn học liệu/)).not.toBeInTheDocument()
})

it('deletes a chat session after confirmation dialog and shows a green floating top toast', async () => {
  listConversations.mockResolvedValue({
    results: [
      { id: 'conv', title: 'ALU là gì?', updated_at: '2026-12-06T04:30:16Z' },
      { id: 'conv-2', title: 'Thanh ghi là gì?', updated_at: '2026-12-05T20:25:22Z' },
    ],
    next_cursor: null,
  })
  render(<SessionAssistant scope={scope} documentId="doc" documentVersion="v" />)
  expect(await screen.findByText(/Đáp án đã lưu/)).toBeVisible()

  await userEvent.click(screen.getByRole('button', { name: 'Lịch sử' }))
  const trashButton = await screen.findByRole('button', { name: 'Xóa phiên ALU là gì?' })
  await userEvent.click(trashButton)

  expect(screen.getByRole('heading', { name: 'Xác nhận xóa phiên chat' })).toBeVisible()
  expect(screen.getByText(/Hành động này không thể hoàn tác/)).toBeVisible()

  await userEvent.click(screen.getByRole('button', { name: 'Hủy' }))
  expect(deleteConversation).not.toHaveBeenCalled()
  expect(screen.queryByRole('heading', { name: 'Xác nhận xóa phiên chat' })).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Xóa phiên ALU là gì?' }))
  await userEvent.click(screen.getByRole('button', { name: 'Có, xóa phiên' }))

  await waitFor(() => expect(deleteConversation).toHaveBeenCalledWith('conv'))
  expect(screen.queryByRole('button', { name: 'Mở phiên ALU là gì?' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Mở phiên Thanh ghi là gì?' })).toBeVisible()
  expect(await screen.findByText('Đã xóa phiên chat thành công.')).toBeVisible()
  expect(document.querySelector('.top-toast-success')).toBeInTheDocument()
})

it('shows a red floating top toast when deleting a chat session fails', async () => {
  listConversations.mockResolvedValue({
    results: [{ id: 'conv', title: 'ALU là gì?', updated_at: '2026-12-06T04:30:16Z' }],
    next_cursor: null,
  })
  deleteConversation.mockRejectedValueOnce({ status: 409, data: { code: 'CONVERSATION_BUSY' } })
  render(<SessionAssistant scope={scope} documentId="doc" documentVersion="v" />)
  await screen.findByText(/Đáp án đã lưu/)

  await userEvent.click(screen.getByRole('button', { name: 'Lịch sử' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Xóa phiên ALU là gì?' }))
  await userEvent.click(screen.getByRole('button', { name: 'Có, xóa phiên' }))

  expect(await screen.findByText('Không thể tải hội thoại.')).toBeVisible()
  expect(document.querySelector('.top-toast-error')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Mở phiên ALU là gì?' })).toBeVisible()
})
