import { describe, it, expect, vi, beforeEach } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
vi.mock('../../services/document.service', () => ({ listDocuments:vi.fn(), uploadDocument:vi.fn(), documentStatus:vi.fn(), retryDocument:vi.fn(), documentExtraction:vi.fn(), changeDocumentAiAccess:vi.fn() }))
import { listDocuments, uploadDocument, retryDocument, documentStatus, documentExtraction, changeDocumentAiAccess } from '../../services/document.service'
import CourseDocuments from './CourseDocuments'

describe('course materials', () => {
  beforeEach(() => { vi.clearAllMocks();listDocuments.mockResolvedValue([]) })
  it('revokes and restores AI access without unpublishing or disabling PDF controls', async () => {
    const user = userEvent.setup()
    listDocuments.mockResolvedValue([{document_id:'d1',title:'CPU',version_id:'v1',is_published:true,
      extraction_status:'READY',watermark_status:'READY',rag_ready:true,ai_allowed:true}])
    changeDocumentAiAccess.mockImplementation(async (id, allowed) => ({document_id:id,ai_allowed:allowed}))
    render(<CourseDocuments courseId="course" canManage />)
    expect(await screen.findByText('Sẵn sàng cho trợ lý AI')).toBeVisible()
    await user.click(screen.getByRole('button',{name:'Thu hồi quyền AI'}))
    expect(changeDocumentAiAccess).toHaveBeenCalledWith('d1',false)
    expect(screen.queryByText('Sẵn sàng cho trợ lý AI')).not.toBeInTheDocument()
    expect(screen.getByText(/Đã thu hồi quyền sử dụng học liệu/)).toBeVisible()
    for (const name of ['Xem PDF','Thu hồi công bố','Cho phép tải bản sạch']) {
      expect(screen.getByRole('button',{name})).toBeEnabled()
    }
    await user.click(screen.getByRole('button',{name:'Cho phép AI'}))
    expect(changeDocumentAiAccess).toHaveBeenLastCalledWith('d1',true)
    expect(screen.getByText('Sẵn sàng cho trợ lý AI')).toBeVisible()
  })
  it('keeps the saved AI setting when the change fails', async () => {
    listDocuments.mockResolvedValue([{document_id:'d1',title:'CPU',ai_allowed:false,rag_ready:true}])
    changeDocumentAiAccess.mockRejectedValueOnce({status:503})
    render(<CourseDocuments courseId="course" canManage />)
    await userEvent.click(await screen.findByRole('button',{name:'Cho phép AI'}))
    expect(screen.getByRole('alert')).toBeVisible()
    expect(screen.getByRole('button',{name:'Cho phép AI'})).toBeEnabled()
    expect(screen.queryByText('Sẵn sàng cho trợ lý AI')).not.toBeInTheDocument()
  })
  it('keeps polling a retryable indexing failure until AI is ready', async () => {
    vi.useFakeTimers()
    try {
      listDocuments.mockResolvedValue([{document_id:'d1',version_id:'v1',title:'Lesson',
        extraction_status:'EXTRACTED',indexing_status:'FAILED',indexing_retry_pending:true}])
      documentStatus.mockResolvedValueOnce({document_id:'d1',version_id:'v1',extraction_status:'EXTRACTED',
        indexing_status:'QUEUED',indexing_retry_pending:false}).mockResolvedValue({document_id:'d1',version_id:'v1',
        extraction_status:'READY',indexing_status:'SUCCEEDED',rag_ready:true})
      const view=render(<CourseDocuments courseId="course" canManage />)
      await act(async () => { await Promise.resolve() })
      await act(async () => { await vi.advanceTimersByTimeAsync(4000) })
      expect(screen.getByText('Sẵn sàng cho trợ lý AI')).toBeVisible()
      const calls=documentStatus.mock.calls.length
      await act(async () => { await vi.advanceTimersByTimeAsync(6000) })
      expect(documentStatus).toHaveBeenCalledTimes(calls)
      view.unmount()
    } finally { vi.useRealTimers() }
  })
  it('ignores a status response carrying a different version identity', async () => {
    vi.useFakeTimers()
    try {
      listDocuments.mockResolvedValue([{document_id:'d1',version_id:'v2',title:'Lesson',file_name:'new.pdf',extraction_status:'QUEUED'}])
      documentStatus.mockResolvedValue({document_id:'d1',version_id:'v1',file_name:'old.pdf',extraction_status:'FAILED'})
      render(<CourseDocuments courseId="course" canManage />)
      await act(async () => { await Promise.resolve() })
      await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
      expect(screen.getByText('new.pdf')).toBeVisible()
      expect(screen.getByText('Đang chờ xử lý')).toBeVisible()
    } finally { vi.useRealTimers() }
  })
  it('does not overwrite a refreshed version with an outstanding old status', async () => {
    vi.useFakeTimers()
    try {
      let resolveRefresh, resolveOldStatus
      listDocuments.mockResolvedValueOnce([{document_id:'d1',version_id:'v1',title:'Lesson',file_name:'old.pdf',extraction_status:'QUEUED'}])
        .mockImplementationOnce(() => new Promise((resolve) => { resolveRefresh=resolve }))
      documentStatus.mockImplementationOnce(() => new Promise((resolve) => { resolveOldStatus=resolve }))
      render(<CourseDocuments courseId="course" canManage />)
      await act(async () => { await Promise.resolve() })
      await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
      await act(async () => {
        fireEvent.click(screen.getByRole('button',{name:'Làm mới danh sách'}))
        resolveRefresh([{document_id:'d1',version_id:'v2',title:'Lesson',file_name:'new.pdf',extraction_status:'EXTRACTED'}])
        resolveOldStatus({document_id:'d1',version_id:'v1',file_name:'old.pdf',extraction_status:'EXTRACTED'})
      })
      expect(screen.getByText('new.pdf')).toBeVisible()
      expect(screen.queryByText('old.pdf')).not.toBeInTheDocument()
    } finally { vi.useRealTimers() }
  })
  it('lets the owner inspect extraction with physical page numbers', async () => {
    listDocuments.mockResolvedValue([{document_id:'d1',version_id:'v1',title:'Lesson',extraction_status:'EXTRACTED'}])
    documentExtraction.mockResolvedValue({pages:[{page_number:1,text:'Nội dung trang một'},{page_number:2,text:'Nội dung trang hai'}]})
    render(<CourseDocuments courseId="course" canManage />)
    await userEvent.click(await screen.findByRole('button',{name:'Kiểm tra trích xuất'}))
    expect(documentExtraction).toHaveBeenCalledWith('d1','v1')
    expect(await screen.findByText('Nội dung trang hai')).toBeVisible()
    expect(screen.getByText('Trang PDF 2')).toBeVisible()
  })
  it('clears inspected text and metadata when a refresh detects revoked access', async () => {
    listDocuments.mockResolvedValueOnce([{document_id:'d1',version_id:'v1',title:'Lesson',extraction_status:'EXTRACTED'}]).mockRejectedValueOnce({status:404})
    documentExtraction.mockResolvedValue({pages:[{page_number:1,text:'Private extracted text'}]})
    render(<CourseDocuments courseId="course" canManage />)
    await userEvent.click(await screen.findByRole('button',{name:'Kiểm tra trích xuất'}))
    await screen.findByText('Private extracted text')
    await userEvent.click(screen.getByRole('button',{name:'Làm mới danh sách'}))
    await screen.findByRole('alert')
    expect(screen.queryByText('Private extracted text')).not.toBeInTheDocument()
    expect(screen.queryByText('Lesson')).not.toBeInTheDocument()
  })
  it('uploads a PDF and displays queued status without claiming RAG is ready', async () => {
    uploadDocument.mockResolvedValue({ document_id:'d1', version_id:'v1', extraction_status:'QUEUED' })
    render(<CourseDocuments courseId="course" canManage />)
    await waitFor(() => expect(screen.getByLabelText('Tài liệu học tập (PDF, DOCX, PPTX, TXT)')).toBeEnabled())
    expect(screen.queryByText('Chưa có học liệu.')).not.toBeInTheDocument()
    await userEvent.upload(screen.getByLabelText('Tài liệu học tập (PDF, DOCX, PPTX, TXT)'),new File(['pdf'],'sample.pdf',{type:'application/pdf'}))
    await userEvent.click(screen.getByRole('button',{name:'Tải tài liệu lên'}))
    await waitFor(() => expect(uploadDocument).toHaveBeenCalled())
    expect(await screen.findByText('Đang chờ xử lý')).toBeVisible()
    expect(screen.queryByText('RAG sẵn sàng')).not.toBeInTheDocument()
  })
  it('keeps the upload key when a network error leaves the result uncertain', async () => {
    uploadDocument.mockRejectedValueOnce({status:0}).mockResolvedValueOnce({document_id:'d1',version_id:'v1',extraction_status:'EXTRACTED'})
    render(<CourseDocuments courseId="course" canManage />)
    await waitFor(() => expect(screen.getByLabelText('Tài liệu học tập (PDF, DOCX, PPTX, TXT)')).toBeEnabled())
    expect(screen.queryByText('Chưa có học liệu.')).not.toBeInTheDocument()
    await userEvent.upload(screen.getByLabelText('Tài liệu học tập (PDF, DOCX, PPTX, TXT)'),new File(['pdf'],'sample.pdf',{type:'application/pdf'}))
    await userEvent.click(screen.getByRole('button',{name:'Tải tài liệu lên'}))
    await screen.findByRole('alert')
    await userEvent.click(screen.getByRole('button',{name:'Tải tài liệu lên'}))
    await waitFor(() => expect(uploadDocument).toHaveBeenCalledTimes(2))
    expect(uploadDocument.mock.calls[0][3]).toBe(uploadDocument.mock.calls[1][3])
  })
  it('allows teacher retry for failed extraction using its version', async () => {
    listDocuments.mockResolvedValue([{document_id:'d1',version_id:'v1',title:'Lesson',extraction_status:'FAILED',error_code:'OCR_REQUIRED'}])
    retryDocument.mockResolvedValue({document_id:'d1',version_id:'v1',extraction_status:'QUEUED'})
    render(<CourseDocuments courseId="course" canManage />)
    await userEvent.click(await screen.findByRole('button',{name:'Thử xử lý lại'}))
    expect(retryDocument).toHaveBeenCalledWith('d1','v1',expect.any(String))
  })
  it('shows metadata to students without upload or clean download controls', async () => {
    listDocuments.mockResolvedValue([{document_id:'d1',title:'Lesson',extraction_status:'EXTRACTED',page_count:3}])
    render(<CourseDocuments courseId="course" />)
    expect(await screen.findByText('Lesson')).toBeVisible()
    expect(screen.queryByLabelText('Tài liệu học tập (PDF, DOCX, PPTX, TXT)')).not.toBeInTheDocument()
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })
  it('stops polling after extraction finishes and on unmount', async () => {
    vi.useFakeTimers()
    try {
      listDocuments.mockResolvedValue([{document_id:'d1',version_id:'v1',title:'Lesson',extraction_status:'QUEUED'}])
      documentStatus.mockResolvedValue({document_id:'d1',version_id:'v1',extraction_status:'EXTRACTED'})
      const view=render(<CourseDocuments courseId="course" canManage />)
      await act(async () => { await Promise.resolve() })
      await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
      expect(screen.getByText('Đã trích xuất')).toBeVisible()
      await act(async () => { await vi.advanceTimersByTimeAsync(6000) })
      expect(documentStatus).toHaveBeenCalledTimes(1)
      view.unmount()
      await vi.advanceTimersByTimeAsync(6000)
      expect(documentStatus).toHaveBeenCalledTimes(1)
    } finally { vi.useRealTimers() }
  })
  it('clears cached metadata when access is revoked during polling', async () => {
    vi.useFakeTimers()
    try {
      listDocuments.mockResolvedValue([{document_id:'d1',version_id:'v1',title:'Private Lesson',extraction_status:'QUEUED'}])
      documentStatus.mockRejectedValue({status:404})
      render(<CourseDocuments courseId="course" />)
      await act(async () => { await Promise.resolve() })
      await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
      expect(screen.queryByText('Private Lesson')).not.toBeInTheDocument()
      expect(screen.getByRole('alert')).toHaveTextContent('không có quyền')
    } finally { vi.useRealTimers() }
  })

  it('blocks upload while initial metadata is loading to avoid a late list overwriting it', async () => {
    let resolveList
    listDocuments.mockReturnValue(new Promise((resolve) => { resolveList=resolve }))
    render(<CourseDocuments courseId="course" canManage />)
    expect(screen.getByRole('button',{name:'Tải tài liệu lên'})).toBeDisabled()
    expect(screen.getByLabelText('Tài liệu học tập (PDF, DOCX, PPTX, TXT)')).toBeDisabled()
    await act(async () => { resolveList([]) })
    expect(screen.getByRole('button',{name:'Tải tài liệu lên'})).toBeEnabled()
  })

})

it('exposes permitted downloads inside the student lesson workspace', async () => {
  listDocuments.mockResolvedValue([{document_id:'d1',version_id:'v1',title:'Lesson',is_published:true,material_policy:'PUBLIC_DOWNLOAD'}])
  const {unmount}=render(<CourseDocuments courseId="course" sessionId="session" workspace selectedDocumentId="d1" />)
  expect(await screen.findByRole('button',{name:'Tải PDF'})).toBeEnabled()
  expect(screen.queryByRole('button',{name:'Xem PDF'})).not.toBeInTheDocument()
  unmount()
  listDocuments.mockResolvedValue([{document_id:'d1',version_id:'v1',title:'Lesson',is_published:true,material_policy:'PROTECTED'}])
  render(<CourseDocuments courseId="course" sessionId="session" workspace selectedDocumentId="d1" />)
  await waitFor(()=>expect(listDocuments).toHaveBeenCalledTimes(2))
  expect(screen.queryByRole('button',{name:'Tải PDF'})).not.toBeInTheDocument()
})
