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
  expect(save.mock.calls.at(-1)[0]).toMatchObject({mode:'PRACTICE',duration_seconds:null})
  await userEvent.click(screen.getByRole('combobox',{name:'Chế độ'}))
  await userEvent.click(screen.getByRole('option',{name:'Kiểm tra'}))
  expect(screen.getByLabelText('Thời lượng (phút)')).toHaveValue(10)
  await userEvent.click(screen.getByRole('button',{name:'Lưu bài tập',exact:true}))
  expect(save.mock.calls.at(-1)[0]).toMatchObject({mode:'TEST',duration_seconds:600})
})
