import { act, render, screen, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import userEvent from '@testing-library/user-event'
import { vi, expect, it, beforeEach } from 'vitest'
import SessionAssistant from './SessionAssistant'
import ChatAnswer from './ChatAnswer'
import { sendChat, sendChatFeedback } from '../../services/ai.service'

vi.mock('../../services/ai-models.service', () => ({ getAIModels: vi.fn().mockResolvedValue({ models: [
  { profile: 'tuned_rag', name: 'Ayo-Noob-1.0', available: true },
  { profile: 'base_rag', name: 'Qwen2.5 7B NF4', available: true },
] }) }))
vi.mock('../../services/ai-models.service', () => ({ getAIModels: vi.fn().mockResolvedValue({ models: [
  { profile: 'tuned_rag', name: 'Ayo-Noob-1.0', available: true },
  { profile: 'base_rag', name: 'Qwen2.5 7B NF4', available: true },
] }) }))
vi.mock('../../services/ai.service', () => ({ sendChat: vi.fn(), sendChatFeedback: vi.fn(), chatErrorMessage: () => 'Không thể sử dụng AI.' }))
const scope={course_id:'c1',classroom_id:'r1',session_id:'s1'}
const citation={label:1,document_id:'d1',version_id:'v1',chunk_id:'ch1',document_title:'Tài liệu',page_number:3,excerpt:'Đoạn trích nguyên văn từ PDF.'}
const response={request_id:'answer-1',status:'ANSWERED',answer:'Nội dung [1]',citations:[citation]}
beforeEach(() => {
  sendChat.mockReset(); sendChat.mockResolvedValue(response)
  sendChatFeedback.mockReset(); sendChatFeedback.mockImplementation(async (_id,rating)=>({rating}))
  vi.stubGlobal('matchMedia',()=>({matches:true}))
})

it('sends server selectors only and opens a trusted citation', async () => {
  const open=vi.fn()
  render(<SessionAssistant scope={scope} onOpenCitation={open} />)
  await userEvent.type(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'}),'Nội dung?')
  await userEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}))
  expect(await screen.findByRole('button',{name:'Trích dẫn [1]'})).toBeVisible()
  expect(sendChat).toHaveBeenCalledWith({...scope,mode:'qa',question:'Nội dung?'},expect.objectContaining({signal:expect.any(AbortSignal)}))
  expect(screen.queryByRole('button',{name:'[1] Tài liệu — trang 3'})).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Nguồn học liệu (1)'})).toHaveAttribute('aria-expanded','false')
  await userEvent.click(screen.getByText('Nguồn học liệu (1)'))
  await userEvent.click(screen.getByRole('button',{name:'[1] Tài liệu — trang 3'}))
  expect(open).toHaveBeenCalledWith(citation)
  await userEvent.click(screen.getByText('Nguồn học liệu (1)'))
  expect(screen.queryByRole('button',{name:'[1] Tài liệu — trang 3'})).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Nguồn học liệu (1)'})).toHaveAttribute('aria-expanded','false')
})

it('posts questions into a retained conversation and clears the composer', async () => {
  render(<SessionAssistant scope={scope} />)
  const input=screen.getByRole('textbox',{name:'Câu hỏi cho ayo'})
  await userEvent.type(input,'Câu hỏi đầu{Enter}')
  expect(await screen.findByText('Câu hỏi đầu')).toBeVisible()
  expect(input).toHaveValue('')
  await screen.findByRole('button',{name:'Trích dẫn [1]'})
  sendChat.mockResolvedValueOnce({...response,request_id:'answer-2',answer:'Câu trả lời tiếp theo'})
  await userEvent.type(input,'Câu hỏi sau{Enter}')
  expect(await screen.findByText('Câu trả lời tiếp theo')).toBeVisible()
  expect(screen.getByText('Câu hỏi đầu')).toBeVisible()
  expect(screen.getByText('Câu hỏi sau')).toBeVisible()
})

it('previews the original excerpt on hover or focus and retains the PDF source', async () => {
  render(<SessionAssistant scope={scope} />)
  await userEvent.type(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'}),'Nguồn?{Enter}')
  const marker=await screen.findByRole('button',{name:'Trích dẫn [1]'})
  await userEvent.hover(marker)
  expect(screen.getByRole('tooltip')).toHaveTextContent('Đoạn trích nguyên văn từ PDF.')
  await userEvent.unhover(marker)
  await waitFor(() => expect(screen.queryByRole('tooltip')).not.toBeInTheDocument())
  marker.focus()
  expect(await screen.findByRole('tooltip')).toHaveTextContent('trang 3')
  await userEvent.click(screen.getByText('Nguồn học liệu (1)'))
  expect(screen.getByRole('button',{name:'[1] Tài liệu — trang 3'})).toBeVisible()
})

it('saves changes to answer feedback and does not claim success on failure', async () => {
  render(<SessionAssistant scope={scope} />)
  await userEvent.type(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'}),'Đánh giá{Enter}')
  const like=await screen.findByRole('button',{name:'Thích câu trả lời'})
  await userEvent.click(like)
  expect(like).toHaveAttribute('aria-pressed','true')
  expect(sendChatFeedback).toHaveBeenLastCalledWith('answer-1','LIKE',expect.anything())
  await userEvent.click(like)
  expect(like).toHaveAttribute('aria-pressed','false')
  sendChatFeedback.mockRejectedValueOnce(new Error('offline'))
  await userEvent.click(screen.getByRole('button',{name:'Không thích câu trả lời'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Chưa lưu được đánh giá')
  expect(screen.getByRole('button',{name:'Không thích câu trả lời'})).toHaveAttribute('aria-pressed','false')
})

it('shows thinking while pending and keeps the question on failure', async () => {
  let reject
  sendChat.mockImplementation(()=>new Promise((_resolve, fail)=>{reject=fail}))
  render(<SessionAssistant scope={scope} />)
  await userEvent.type(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'}),'Giải thích{Enter}')
  expect(screen.getByRole('status')).toHaveTextContent('Đang suy nghĩ')
  expect(screen.getByText('Giải thích')).toBeVisible()
  reject(new Error('offline'))
  expect(await screen.findByRole('alert')).toBeVisible()
  expect(screen.getByText('Giải thích')).toBeVisible()
})

it('uses Shift+Enter for a newline instead of submitting', async () => {
  render(<SessionAssistant scope={scope} />)
  const input=screen.getByRole('textbox',{name:'Câu hỏi cho ayo'})
  await userEvent.type(input,'Dòng đầu{Shift>}{Enter}{/Shift}Dòng sau')
  expect(input).toHaveValue('Dòng đầu\nDòng sau')
  expect(sendChat).not.toHaveBeenCalled()
})

it('keeps a focused citation preview open when the pointer leaves', async () => {
  render(<SessionAssistant scope={scope} />)
  await userEvent.type(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'}),'Nguồn?{Enter}')
  const marker=await screen.findByRole('button',{name:'Trích dẫn [1]'})
  await userEvent.click(marker)
  await userEvent.unhover(marker)
  await new Promise((resolve)=>setTimeout(resolve,200))
  expect(screen.getByRole('tooltip')).toBeVisible()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
})

it('reveals words over time and then exposes interactive citations', async () => {
  vi.stubGlobal('matchMedia',()=>({matches:false}))
  vi.useFakeTimers()
  try {
    const {container}=render(<ChatAnswer result={response} />)
    expect(container.querySelector('.ai-chat-answer [aria-hidden="true"]')).toHaveTextContent('')
    await act(async()=>{vi.advanceTimersByTime(24)})
    expect(container.querySelector('.ai-chat-answer [aria-hidden="true"]')).toHaveTextContent('Nội')
    await act(async()=>{vi.advanceTimersByTime(200)})
    expect(screen.getByRole('button',{name:'Trích dẫn [1]'})).toBeVisible()
    expect(container.querySelector('.ai-typing-cursor')).toBeNull()
  } finally { vi.useRealTimers() }
})

it('ignores a late response after scope changes', async () => {
  let finish
  sendChat.mockImplementation(() => new Promise((resolve) => { finish=resolve }))
  const {rerender}=render(<SessionAssistant scope={scope} />)
  await userEvent.type(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'}),'Câu hỏi cũ')
  await userEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}))
  const signal=sendChat.mock.calls[0][1].signal
  rerender(<SessionAssistant scope={{...scope,session_id:'s2'}} />)
  await waitFor(() => expect(signal.aborted).toBe(true))
  finish(response)
  await waitFor(() => expect(screen.queryByText('Nội dung [1]')).not.toBeInTheDocument())
})

it('shows service errors and allows retry', async () => {
  sendChat.mockRejectedValue(new Error('secret'))
  render(<SessionAssistant scope={scope} />)
  await userEvent.type(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'}),'Nội dung?')
  await userEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Không thể sử dụng AI.')
  expect(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'})).toBeEnabled()
})

it('opens practice hints without sending and submits only the learner question', async () => {
  render(<StrictMode><SessionAssistant scope={scope} exercise={{assessment_id:'a1',question_id:'q1',assessment_title:'CPU',question_number:2,question_prompt:'ALU là gì?'}} /></StrictMode>)
  await act(async () => {})
  expect(sendChat).not.toHaveBeenCalled()
  expect(screen.queryByText('Gợi ý cách tiếp cận bài này, không đưa lời giải hoàn chỉnh.')).not.toBeInTheDocument()
  await userEvent.type(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'}),'Em cần đọc yêu cầu thứ hai ở đâu?')
  await userEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}))
  await waitFor(() => expect(sendChat).toHaveBeenCalledTimes(1))
  expect(sendChat.mock.calls[0][0]).toEqual({...scope,mode:'hint',hint_action:'initial',assessment_id:'a1',question_id:'q1',question:'Em cần đọc yêu cầu thứ hai ở đâu?'})
  expect(screen.queryByRole('combobox',{name:'Cách hỗ trợ'})).not.toBeInTheDocument()
  expect(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'})).toHaveAttribute('placeholder','Bạn đang vướng ở bước nào?')
  await screen.findByRole('button',{name:'Gợi ý bước tiếp theo'})
  await userEvent.click(screen.getByRole('button',{name:'Gợi ý bước tiếp theo'}))
  await waitFor(() => expect(sendChat).toHaveBeenCalledTimes(2))
  expect(sendChat.mock.calls[1][0]).toMatchObject({mode:'hint',assessment_id:'a1',question_id:'q1',hint_action:'next_step',previous_hint_id:'answer-1'})
})

it('offers a draft at the last step and keeps explanation at the server-owned step', async () => {
  sendChat.mockResolvedValue({...response,hint:{step:2,can_advance:false}})
  render(<SessionAssistant scope={scope} exercise={{assessment_id:'a1'}} />)
  await userEvent.click(screen.getByRole('button',{name:'Gợi ý cách bắt đầu'}))
  await userEvent.click(await screen.findByRole('button',{name:'Thử trả lời'}))
  expect(screen.getByRole('textbox',{name:'Câu hỏi cho ayo'})).toHaveFocus()
  expect(screen.queryByRole('button',{name:'Gợi ý bước tiếp theo'})).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button',{name:'Giải thích rõ yêu cầu đề'}))
  await waitFor(()=>expect(sendChat).toHaveBeenCalledTimes(2))
  expect(sendChat.mock.calls[1][0]).toMatchObject({hint_action:'explain_task',previous_hint_id:'answer-1'})
})

it('opening reopening and changing exercises never send an unsolicited hint', async () => {
  const exercise={assessment_id:'a1',question_id:'q1'}
  const view=render(<SessionAssistant scope={scope} exercise={exercise} documentId="d1" visible={false} />)
  expect(sendChat).not.toHaveBeenCalled()
  view.rerender(<SessionAssistant scope={scope} exercise={exercise} documentId="d1" visible />)
  await act(async () => {})
  expect(sendChat).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button',{name:'Gợi ý cách bắt đầu'}))
  await screen.findByRole('button',{name:'Trích dẫn [1]'})
  view.rerender(<SessionAssistant scope={scope} exercise={exercise} documentId="d1" visible={false} />)
  view.rerender(<SessionAssistant scope={scope} exercise={{...exercise}} documentId="d2" visible />)
  expect(screen.getByRole('button',{name:'Trích dẫn [1]'})).toBeVisible()
  expect(sendChat).toHaveBeenCalledTimes(1)
  view.rerender(<SessionAssistant scope={scope} exercise={{assessment_id:'another'}} visible />)
  await act(async () => {})
  expect(sendChat).toHaveBeenCalledTimes(1)
})

it('shows an initial hint failure and retries only after an explicit click', async () => {
  sendChat.mockRejectedValueOnce(new Error('offline'))
  render(<SessionAssistant scope={scope} exercise={{assessment_id:'a1'}} />)
  expect(sendChat).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button',{name:'Gợi ý cách bắt đầu'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Không thể sử dụng AI.')
  expect(sendChat).toHaveBeenCalledTimes(1)
  await userEvent.click(screen.getByRole('button',{name:'Thử lại gợi ý'}))
  await screen.findByRole('button',{name:'Trích dẫn [1]'})
  expect(sendChat).toHaveBeenCalledTimes(2)
})

it('retries a failed next step with the original action and previous hint', async () => {
  render(<SessionAssistant scope={scope} exercise={{assessment_id:'a1'}} />)
  await userEvent.click(screen.getByRole('button',{name:'Gợi ý cách bắt đầu'}))
  const next=await screen.findByRole('button',{name:'Gợi ý bước tiếp theo'})
  sendChat.mockRejectedValueOnce(new Error('offline'))
  await userEvent.click(next)
  await userEvent.click(await screen.findByRole('button',{name:'Thử lại gợi ý'}))
  await waitFor(()=>expect(sendChat).toHaveBeenCalledTimes(3))
  expect(sendChat.mock.calls[2][0]).toEqual(sendChat.mock.calls[1][0])
})

it('supports opt-in general knowledge mode in standalone QA and hides the switch in exercise hint mode', async () => {
  sendChat.mockResolvedValueOnce({
    request_id: 'gen-2',
    status: 'ANSWERED',
    mode: 'general',
    knowledge_source: 'general',
    answer: 'TCP bảo đảm truyền tin cậy qua cơ chế bắt tay ba bước.',
    citations: [],
  })
  const view = render(<SessionAssistant scope={scope} />)
  const source = screen.getByRole('combobox', { name: 'Chế độ' })
  const model = screen.getByRole('combobox', { name: 'Mô hình AI' })
  await userEvent.click(model)
  await userEvent.click(screen.getByRole('option', { name: 'Qwen2.5 7B NF4', exact: true }))
  expect(model).toHaveTextContent('Qwen2.5 7B NF4')
  expect(sendChat).not.toHaveBeenCalled()
  await userEvent.click(source)
  await userEvent.click(screen.getByRole('option', { name: 'Kiến thức tổng quát', exact: true }))
  expect(source).toHaveTextContent('Kiến thức tổng quát')
  expect(screen.getByText('Ayo có thể sai - Hãy đối chiếu với học liệu')).toBeVisible()
  await userEvent.type(screen.getByRole('textbox', { name: 'Câu hỏi cho ayo' }), 'TCP là gì?{Enter}')
  expect(await screen.findByText('Kiến thức tổng quát · Không trích dẫn từ học liệu khóa học')).toBeVisible()
  expect(sendChat).toHaveBeenCalledWith({ ...scope, model_profile: 'base_rag', mode: 'general', question: 'TCP là gì?' }, expect.anything())
  view.rerender(<SessionAssistant scope={scope} exercise={{ assessment_id: 'a1' }} />)
  expect(screen.queryByRole('combobox', { name: 'Chế độ' })).not.toBeInTheDocument()
  expect(screen.queryByRole('combobox', { name: 'Mô hình AI' })).not.toBeInTheDocument()
})
