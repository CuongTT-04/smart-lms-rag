import { beforeEach, expect, it, vi } from 'vitest'
import { openNotificationTarget } from './notificationNavigation'
vi.mock('../../services/course.service', () => ({ getCourse: vi.fn(async () => ({ id: 'c' })), listClassrooms: vi.fn(async () => [{ id: 'r' }]) }))
beforeEach(() => { window.history.replaceState(null, '', '/'); vi.spyOn(window, 'scrollTo').mockImplementation(() => {}) })
it('opens the exact attempt and changes a navigation revision to reload cached lists', async () => {
  await openNotificationTarget({ course_id: 'c', classroom_id: 'r', session_id: 's', assessment_id: 'a', attempt_id: 'attempt' }, { id: 't', role: 'TEACHER' })
  const values = window.history.state.ohayoNavigation.values
  expect(values['assessment.a.attempt']).toBe('attempt')
  expect(values['notifications.navigation']).toBeTruthy()
})
it('carries course-scope PDF selection to a real document destination', async () => {
  await openNotificationTarget({ course_id: 'c', document_id: 'pdf' }, { id: 's', role: 'STUDENT' })
  expect(window.history.state.ohayoNavigation.values['notifications.document']).toEqual({ course_id: 'c', document_id: 'pdf' })
})
it('opens dashboard Ayo in the exact session and material without sending a question', async () => {
  await openNotificationTarget({ course_id: 'c', classroom_id: 'r', session_id: 's', document_id: 'pdf', assistant: true }, { id: 'student', role: 'STUDENT' })
  const values = window.history.state.ohayoNavigation.values
  expect(values['student.classroom'].classroom_id).toBe('r')
  expect(values['classroom.r.session']).toBe('s')
  expect(values['session.s.document']).toBe('pdf')
  expect(values['session.s.assistant']).toBe(true)
})
it('opens a dashboard classroom at its lessons instead of the announcements tab', async () => {
  await openNotificationTarget({ course_id: 'c', classroom_id: 'r', classroom_tab: 'sessions' }, { id: 'student', role: 'STUDENT' })
  expect(window.history.state.ohayoNavigation.values['classroom.r.tab']).toBe('sessions')
})
