import { expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import AssessmentEditor from './AssessmentEditor'

it('sets each question type independently and reduces answer keys when switching back to single', async () => {
  const save = vi.fn(async () => {})
  const q = {id:'q1',prompt:'Q1',multiple:false,correct_ids:['a'],choices:[{id:'a',text:'A'},{id:'b',text:'B'}],hint:''}
  render(<AssessmentEditor value={{title:'Mixed quiz',kind:'QUIZ',mode:'PRACTICE',duration_seconds:600,due_at:'2099-01-01T00:00:00Z',questions:[q,{...q,id:'q2',prompt:'Q2'}]}} onSave={save} onClose={vi.fn()} />)
  await userEvent.click(screen.getByRole('combobox',{name:'Kiểu trắc nghiệm câu 1'}))
  await userEvent.click(screen.getByRole('option',{name:'Nhiều đáp án'}))
  expect(screen.getAllByRole('checkbox')).toHaveLength(2)
  expect(screen.getAllByRole('radio')).toHaveLength(2)
  await userEvent.click(screen.getByRole('checkbox',{name:'Đáp án đúng câu 1: B'}))
  await userEvent.click(screen.getByRole('button',{name:'Lưu bài tập',exact:true}))
  expect(save.mock.calls.at(-1)[0].questions[0]).toMatchObject({multiple:true,correct_ids:['a','b']})
  await userEvent.click(screen.getByRole('combobox',{name:'Kiểu trắc nghiệm câu 1'}))
  await userEvent.click(screen.getByRole('option',{name:'Một đáp án'}))
  expect(screen.getAllByRole('radio')).toHaveLength(4)
  expect(screen.getByRole('radio',{name:'Đáp án đúng câu 1: A'})).toBeChecked()
  expect(screen.getByRole('radio',{name:'Đáp án đúng câu 1: B'})).not.toBeChecked()
  await userEvent.click(screen.getByRole('button',{name:'Lưu bài tập',exact:true}))
  expect(save.mock.calls.at(-1)[0].questions[0]).toMatchObject({multiple:false,correct_ids:['a']})
})

it('allows unlimited practice and requires a duration again when switching to TEST', async () => {
  const save = vi.fn(async () => {})
  const q = {id:'q1',prompt:'Q1',correct_ids:['a'],choices:[{id:'a',text:'A'},{id:'b',text:'B'}]}
  render(<AssessmentEditor value={{title:'Ôn tập',kind:'QUIZ',mode:'PRACTICE',duration_seconds:600,due_at:'2099-01-01T00:00:00Z',questions:[q]}} onSave={save} onClose={vi.fn()} />)
  await userEvent.click(screen.getByRole('combobox',{name:'Thời gian làm bài'}))
  await userEvent.click(screen.getByRole('option',{name:'Không giới hạn thời gian'}))
  expect(screen.queryByLabelText('Thời lượng (phút)')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button',{name:'Lưu bài tập',exact:true}))
  expect(save.mock.calls.at(-1)[0]).toMatchObject({mode:'PRACTICE',duration_seconds:null,ai_allowed:true})
  await userEvent.click(screen.getByRole('combobox',{name:'Hỗ trợ AI'}))
  await userEvent.click(screen.getByRole('option',{name:'Không cho phép'}))
  expect(screen.getByText(/Ayo không gợi ý cho bài này/)).toBeVisible()
  await userEvent.click(screen.getByRole('button',{name:'Lưu bài tập',exact:true}))
  expect(save.mock.calls.at(-1)[0]).toMatchObject({mode:'PRACTICE',duration_seconds:null,ai_allowed:false})
  await userEvent.click(screen.getByRole('combobox',{name:'Chế độ'}))
  await userEvent.click(screen.getByRole('option',{name:'Kiểm tra'}))
  expect(screen.getByLabelText('Thời lượng (phút)')).toHaveValue(10)
  expect(screen.queryByRole('combobox',{name:'Hỗ trợ AI'})).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button',{name:'Lưu bài tập',exact:true}))
  expect(save.mock.calls.at(-1)[0]).toMatchObject({mode:'TEST',duration_seconds:600,ai_allowed:false})
  await userEvent.click(screen.getByRole('combobox',{name:'Chế độ'}))
  await userEvent.click(screen.getByRole('option',{name:'Ôn tập'}))
  expect(screen.getByRole('combobox',{name:'Hỗ trợ AI'})).toHaveTextContent('Không cho phép')
})

it('defaults to allowing hints on a new exercise and saves the teacher choice for text practice', async () => {
  const save = vi.fn()
  render(<AssessmentEditor onSave={save} onClose={vi.fn()} />)
  expect(screen.getByRole('combobox',{name:'Hỗ trợ AI'})).toHaveTextContent('Cho phép')
  await userEvent.type(screen.getByLabelText('Tên bài tập'), 'Bài luyện tập')
  await userEvent.click(screen.getByRole('combobox',{name:'Loại bài'}))
  await userEvent.click(screen.getByRole('option',{name:'Tự luận / nộp file'}))
  await userEvent.click(screen.getByRole('combobox',{name:'Hỗ trợ AI'}))
  await userEvent.click(screen.getByRole('option',{name:'Không cho phép'}))
  await userEvent.click(screen.getByRole('button',{name:'Lưu bài tập'}))
  expect(save).toHaveBeenCalledWith(expect.objectContaining({mode:'PRACTICE',kind:'TEXT',ai_allowed:false}))
})

it('loads a disabled practice setting and lets the teacher re-enable hints', async () => {
  const save = vi.fn()
  render(<AssessmentEditor value={{title:'Ôn tập',kind:'TEXT',mode:'PRACTICE',ai_allowed:false}} onSave={save} onClose={vi.fn()} />)
  const selector = screen.getByRole('combobox',{name:'Hỗ trợ AI'})
  expect(selector).toHaveTextContent('Không cho phép')
  await userEvent.click(selector)
  await userEvent.click(screen.getByRole('option',{name:'Cho phép'}))
  await userEvent.click(screen.getByRole('button',{name:'Lưu bài tập'}))
  expect(save).toHaveBeenCalledWith(expect.objectContaining({ai_allowed:true}))
})
