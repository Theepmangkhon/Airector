import { supabase } from '../lib/supabase'

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/$/, '')

async function getAuthHeaders(extra = {}) {
  const headers = { ...extra }
  try {
    const { data } = await supabase.auth.getSession()
    const token = data?.session?.access_token
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  } catch {
    // ignore session errors
  }
  return headers
}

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

async function apiRequest(path, options = {}) {
  const headers = await getAuthHeaders({
    ...(options.body ? { 'Content-Type': 'application/json' } : {}),
    ...(options.headers || {}),
  })
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  })
  return handleJsonResponse(response)
}

// ----------------------------------------------------------------------
// CONFIG & DYNAMIC PROMPT PREVIEW
// ----------------------------------------------------------------------
export function previewDynamicPrompt(payload) {
  return apiRequest('/api/config/preview-prompt', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

// ----------------------------------------------------------------------
// PROJECT MANAGEMENT (DATABASE-BACKED)
// ----------------------------------------------------------------------
export function listProjects() {
  return apiRequest('/api/projects')
}

export function createProject(payload) {
  return apiRequest('/api/projects', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getProjectBundle(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}`)
}

export function updateProject(projectId, payload) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export function deleteProject(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}`, {
    method: 'DELETE',
  })
}

// ----------------------------------------------------------------------
// COMPLETE AI PRODUCTION WORKFLOW
// ----------------------------------------------------------------------
export function startStoryGeneration(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/story/generate`, {
    method: 'POST',
  })
}

export function updateStory(projectId, payload) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/story`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export function approveStory(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/story/approve`, {
    method: 'POST',
  })
}

export function startCharacterGeneration(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/characters/generate`, {
    method: 'POST',
  })
}

export function updateCharacter(projectId, characterId, payload) {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/characters/${encodeURIComponent(characterId)}`,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
    }
  )
}

export function approveCharacters(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/characters/approve`, {
    method: 'POST',
  })
}

export function regenerateCharacter(projectId, characterId) {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/characters/${encodeURIComponent(characterId)}/regenerate`,
    { method: 'POST' }
  )
}

export function regenerateCharacterImage(projectId, characterId) {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/characters/${encodeURIComponent(characterId)}/regenerate-image`,
    { method: 'POST' }
  )
}

export function regenerateCharacterSpriteSheet(projectId, characterId) {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/characters/${encodeURIComponent(characterId)}/regenerate-sprite-sheet`,
    { method: 'POST' }
  )
}

export function regenerateCharacterReferenceView(projectId, characterId, viewKey) {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/characters/${encodeURIComponent(characterId)}/views/${encodeURIComponent(viewKey)}/regenerate`,
    { method: 'POST' }
  )
}

export function startScriptGeneration(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/script/generate`, {
    method: 'POST',
  })
}

export function updateScene(projectId, sceneId, payload) {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/scenes/${encodeURIComponent(sceneId)}`,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
    }
  )
}

export function startSceneProduction(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/scenes/produce`, {
    method: 'POST',
  })
}

export function regenerateScene(projectId, sceneId, revisionNote = '') {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/scenes/${encodeURIComponent(sceneId)}/regenerate`,
    {
      method: 'POST',
      body: JSON.stringify({ revision_note: revisionNote }),
    }
  )
}

export function assembleFinalVideo(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/assemble`, {
    method: 'POST',
  })
}

export function getGenerationJob(jobId) {
  return apiRequest(`/api/jobs/${encodeURIComponent(jobId)}`)
}

export function retryGenerationJob(jobId) {
  return apiRequest(`/api/jobs/${encodeURIComponent(jobId)}/retry`, {
    method: 'POST',
  })
}

// ----------------------------------------------------------------------
// LEGACY / ACT ILLUSTRATION HELPERS
// ----------------------------------------------------------------------
export function generateStory(payload) {
  return apiRequest('/api/story/generate', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function requestActImage(payload) {
  return apiRequest('/api/acts/generate-image', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getActImageJob(jobId) {
  return apiRequest(`/api/acts/jobs/${encodeURIComponent(jobId)}`)
}

export function getProjectActImages(projectId) {
  return apiRequest(`/api/acts/projects/${encodeURIComponent(projectId)}`)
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

// ----------------------------------------------------------------------
// TOKEN WALLET, ONBOARDING & ACCOUNT DELETION
// ----------------------------------------------------------------------
export function getWallet() {
  return apiRequest('/api/wallet')
}

export function spendWalletTokens(amount, description, referenceType = 'usage', referenceId = null) {
  return apiRequest('/api/wallet/spend', {
    method: 'POST',
    body: JSON.stringify({
      amount,
      description,
      reference_type: referenceType,
      reference_id: referenceId,
    }),
  })
}

export function topUpWalletTokens(amount, description) {
  return apiRequest('/api/wallet/topup', {
    method: 'POST',
    body: JSON.stringify({ amount, description }),
  })
}

export function switchMembershipPlan(planName) {
  return apiRequest('/api/wallet/plan', {
    method: 'POST',
    body: JSON.stringify({ plan_name: planName }),
  })
}

export function getOnboardingStatus() {
  return apiRequest('/api/account/onboarding')
}

export function updateOnboardingStatus(completed) {
  return apiRequest('/api/account/onboarding', {
    method: 'POST',
    body: JSON.stringify({ completed: Boolean(completed) }),
  })
}

export function deleteAccount(currentPassword) {
  return apiRequest('/api/account/delete', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword }),
  })
}

// ----------------------------------------------------------------------
// MINIO PROJECT MEDIA LIBRARY & REFERENCE MANAGEMENT
// ----------------------------------------------------------------------
export function getStorageHealth() {
  return apiRequest('/api/storage/health')
}

export function listProjectMedia(projectId, { mediaType, category, limit = 24, offset = 0 } = {}) {
  const params = new URLSearchParams()
  if (mediaType) params.set('media_type', mediaType)
  if (category) params.set('category', category)
  params.set('limit', String(limit))
  params.set('offset', String(offset))
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/media?${params.toString()}`)
}

export function getMediaMetadata(assetId) {
  return apiRequest(`/api/media/${encodeURIComponent(assetId)}`)
}

export function getMediaDownloadUrl(assetId, { expiresIn, download = false } = {}) {
  const params = new URLSearchParams()
  if (expiresIn) params.set('expires_in', String(expiresIn))
  if (download) params.set('download', 'true')
  const qs = params.toString()
  return apiRequest(`/api/media/${encodeURIComponent(assetId)}/download-url${qs ? `?${qs}` : ''}`)
}

export function deleteMediaAsset(assetId) {
  return apiRequest(`/api/media/${encodeURIComponent(assetId)}`, {
    method: 'DELETE',
  })
}

export function getCharacterReferences(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/references/characters`)
}

export function getProjectCharacterReferences(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/character-references`)
}

export function addProjectCharacterReference(projectId, payload) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/character-references`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateProjectCharacterReference(projectId, refId, payload) {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/character-references/${encodeURIComponent(refId)}`,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
    }
  )
}

export function deleteProjectCharacterReference(projectId, refId) {
  return apiRequest(
    `/api/projects/${encodeURIComponent(projectId)}/character-references/${encodeURIComponent(refId)}`,
    {
      method: 'DELETE',
    }
  )
}

export function getSceneReferences(projectId) {
  return apiRequest(`/api/projects/${encodeURIComponent(projectId)}/references/scenes`)
}

async function uploadWithProgress(url, method, formData, onProgress) {
  const headers = await getAuthHeaders()
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open(method, `${API_BASE_URL}${url}`)
    Object.entries(headers).forEach(([k, v]) => {
      xhr.setRequestHeader(k, v)
    })

    if (xhr.upload && typeof onProgress === 'function') {
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) {
          const pct = Math.min(100, Math.round((event.loaded / event.total) * 100))
          onProgress(pct)
        }
      }
    }

    xhr.onload = () => {
      let parsed = null
      try {
        parsed = JSON.parse(xhr.responseText || 'null')
      } catch {
        parsed = null
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        if (typeof onProgress === 'function') onProgress(100)
        resolve(parsed)
      } else {
        const detail = parsed?.detail
        const message = typeof detail === 'string'
          ? detail
          : Array.isArray(detail)
            ? detail.map((item) => item.msg || JSON.stringify(item)).join(', ')
            : `Upload failed (${xhr.status})`
        reject(new Error(message))
      }
    }

    xhr.onerror = () => reject(new Error('Network error during file upload.'))
    xhr.onabort = () => reject(new Error('Upload was cancelled.'))
    xhr.send(formData)
  })
}

export function uploadProjectMedia(
  projectId,
  file,
  { category, assetType, aspectRatio = '16:9', onProgress } = {}
) {
  const formData = new FormData()
  formData.append('file', file)
  if (category) formData.append('category', category)
  if (assetType) formData.append('asset_type', assetType)
  if (aspectRatio) formData.append('aspect_ratio', aspectRatio)
  return uploadWithProgress(
    `/api/projects/${encodeURIComponent(projectId)}/media/upload`,
    'POST',
    formData,
    onProgress
  )
}

export function replaceMediaAsset(assetId, file, { onProgress } = {}) {
  const formData = new FormData()
  formData.append('file', file)
  return uploadWithProgress(
    `/api/media/${encodeURIComponent(assetId)}/replace`,
    'PUT',
    formData,
    onProgress
  )
}
