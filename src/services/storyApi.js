const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/$/, '')

async function handleJsonResponse(response) {
  const result = await response.json().catch(() => null)

  if (!response.ok) {
    const detail = result?.detail
    const message = typeof detail === 'string'
      ? detail
      : Array.isArray(detail)
        ? detail.map((item) => item.msg || JSON.stringify(item)).join(', ')
        : `Request failed (${response.status})`

    throw new Error(message)
  }

  return result
}

export async function generateStory(payload) {
  const response = await fetch(`${API_BASE_URL}/api/story/generate`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  })

  return handleJsonResponse(response)
}

export async function requestActImage(payload) {
  const response = await fetch(`${API_BASE_URL}/api/acts/generate-image`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  })

  return handleJsonResponse(response)
}

export async function getActImageJob(jobId) {
  const response = await fetch(`${API_BASE_URL}/api/acts/jobs/${encodeURIComponent(jobId)}`)
  return handleJsonResponse(response)
}

export async function getProjectActImages(projectId) {
  const response = await fetch(`${API_BASE_URL}/api/acts/projects/${encodeURIComponent(projectId)}`)
  return handleJsonResponse(response)
}

export function resolveMediaUrl(url) {
  if (!url) return null
  if (url.startsWith('http://') || url.startsWith('https://') || url.startsWith('data:')) {
    return url
  }
  if (url.startsWith('/storage/')) {
    return `${API_BASE_URL}${url}`
  }
  return url
}
