import { apiRequest } from './api'

export function getAIModels({ signal } = {}) {
  return apiRequest('/ai/models/', { signal })
}
