export const ACCEPTED_MATERIAL_EXTENSIONS = ['.pdf', '.docx', '.pptx', '.txt']
export const ACCEPTED_MATERIAL_INPUT = '.pdf,.docx,.pptx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.presentationml.presentation,text/plain'

export function isSupportedMaterialFile(file) {
  if (!file?.name) return false
  const lower = file.name.toLowerCase()
  return ACCEPTED_MATERIAL_EXTENSIONS.some((ext) => lower.endsWith(ext))
}
