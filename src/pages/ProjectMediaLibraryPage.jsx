import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileText,
  Film,
  FolderOpen,
  HardDrive,
  Image as ImageIcon,
  Loader2,
  Music,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react'
import WorkflowStepper from '../components/WorkflowStepper'
import MediaPreviewModal from '../components/MediaPreviewModal'
import { useStudio } from '../context/StudioContext'
import {
  deleteMediaAsset,
  getMediaDownloadUrl,
  getProjectBundle,
  getStorageHealth,
  listProjectMedia,
  replaceMediaAsset,
  resolveMediaUrl,
  uploadProjectMedia,
} from '../services/storyApi'

const MEDIA_TABS = [
  { id: '', label: 'All Media' },
  { id: 'image', label: 'Images' },
  { id: 'video', label: 'Videos' },
  { id: 'audio', label: 'Audio' },
  { id: 'subtitle', label: 'Subtitles' },
  { id: 'json', label: 'Exports' },
]

const CATEGORIES = [
  { id: '', label: 'All Categories' },
  { id: 'images', label: 'images' },
  { id: 'references/characters', label: 'references/characters' },
  { id: 'references/scenes', label: 'references/scenes' },
  { id: 'videos', label: 'videos' },
  { id: 'audio', label: 'audio' },
  { id: 'exports', label: 'exports' },
]

const PAGE_SIZE = 12

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export default function ProjectMediaLibraryPage() {
  const { projectId } = useParams()
  const { openFeedback } = useStudio()

  const [bundle, setBundle] = useState(null)
  const [assets, setAssets] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [storageHealth, setStorageHealth] = useState(null)

  const [mediaType, setMediaType] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [sortOrder, setSortOrder] = useState('desc')
  const [page, setPage] = useState(0)

  const [uploadCategory, setUploadCategory] = useState('images')
  const [isDragging, setIsDragging] = useState(false)
  const [uploadQueue, setUploadQueue] = useState([])
  const [isUploading, setIsUploading] = useState(false)

  const [selectedAsset, setSelectedAsset] = useState(null)
  const [previewAsset, setPreviewAsset] = useState(null)
  const [refreshedUrls, setRefreshedUrls] = useState({})
  const [deletingId, setDeletingId] = useState(null)

  const loadProjectAndHealth = useCallback(async () => {
    try {
      const [b, h] = await Promise.all([
        getProjectBundle(projectId),
        getStorageHealth().catch(() => ({ status: 'unhealthy' })),
      ])
      setBundle(b)
      setStorageHealth(h)
    } catch (err) {
      setError(err.message || 'Unable to load project.')
    }
  }, [projectId])

  const loadMedia = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await listProjectMedia(projectId, {
        mediaType: mediaType || undefined,
        category: categoryFilter || undefined,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      })
      const items = res.assets || []
      setAssets(items)
      setTotal(res.total || 0)
      if (items.length > 0) {
        setSelectedAsset((prev) =>
          prev && items.some((i) => i.asset_id === prev.asset_id)
            ? items.find((i) => i.asset_id === prev.asset_id)
            : items[0]
        )
      } else {
        setSelectedAsset(null)
      }
    } catch (err) {
      setError(err.message || 'Unable to load project media.')
    } finally {
      setLoading(false)
    }
  }, [projectId, mediaType, categoryFilter, page])

  useEffect(() => {
    loadProjectAndHealth()
  }, [loadProjectAndHealth])

  useEffect(() => {
    loadMedia()
  }, [loadMedia])

  const filteredAssets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    const base = q
      ? assets.filter((a) =>
          (a.asset_name || '').toLowerCase().includes(q) ||
          (a.metadata?.category || '').toLowerCase().includes(q)
        )
      : [...assets]

    base.sort((a, b) => {
      const ta = new Date(a.created_at || 0).getTime()
      const tb = new Date(b.created_at || 0).getTime()
      return sortOrder === 'asc' ? ta - tb : tb - ta
    })
    return base
  }, [assets, searchQuery, sortOrder])

  const handleFilesUpload = async (fileList) => {
    const files = Array.from(fileList || [])
    if (files.length === 0 || isUploading) return

    setIsUploading(true)
    const initialQueue = files.map((f, idx) => ({
      id: `${f.name}-${idx}-${Date.now()}`,
      name: f.name,
      progress: 0,
      status: 'uploading',
      error: '',
    }))
    setUploadQueue(initialQueue)

    for (let i = 0; i < files.length; i += 1) {
      const file = files[i]
      const itemId = initialQueue[i].id
      try {
        await uploadProjectMedia(projectId, file, {
          category: uploadCategory,
          onProgress: (pct) => {
            setUploadQueue((prev) =>
              prev.map((q) => (q.id === itemId ? { ...q, progress: pct } : q))
            )
          },
        })
        setUploadQueue((prev) =>
          prev.map((q) => (q.id === itemId ? { ...q, progress: 100, status: 'done' } : q))
        )
      } catch (err) {
        setUploadQueue((prev) =>
          prev.map((q) =>
            q.id === itemId ? { ...q, status: 'error', error: err.message || 'Upload failed' } : q
          )
        )
      }
    }

    setIsUploading(false)
    setPage(0)
    await loadMedia()
  }

  const handleRefreshPresignedUrl = async (asset) => {
    try {
      const res = await getMediaDownloadUrl(asset.asset_id)
      if (res?.download_url) {
        setRefreshedUrls((prev) => ({ ...prev, [asset.asset_id]: res.download_url }))
      }
    } catch {
      // ignore silent refresh failure
    }
  }

  const handleDownload = async (asset) => {
    try {
      const res = await getMediaDownloadUrl(asset.asset_id, { download: true })
      const url = resolveMediaUrl(res?.download_url)
      if (!url) throw new Error('Download URL unavailable.')
      const link = document.createElement('a')
      link.href = url
      link.download = asset.asset_name || 'download'
      link.target = '_blank'
      link.rel = 'noopener noreferrer'
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
    } catch (err) {
      openFeedback('Download Failed', err.message || 'Could not generate download URL.', 'ERROR')
    }
  }

  const handleReplace = async (asset, newFile) => {
    if (!newFile) return
    try {
      const res = await replaceMediaAsset(asset.asset_id, newFile)
      openFeedback('Asset Replaced', `"${res.asset?.asset_name}" updated to v${res.asset?.version || 2}.`, 'MEDIA LIBRARY')
      await loadMedia()
      if (previewAsset?.asset_id === asset.asset_id && res?.asset) {
        setPreviewAsset(res.asset)
      }
    } catch (err) {
      openFeedback('Replace Failed', err.message || 'Could not replace asset.', 'ERROR')
    }
  }

  const handleDelete = async (asset) => {
    if (!window.confirm(`Delete "${asset.asset_name}" from this project and MinIO storage?`)) {
      return
    }
    setDeletingId(asset.asset_id)
    try {
      await deleteMediaAsset(asset.asset_id)
      if (previewAsset?.asset_id === asset.asset_id) setPreviewAsset(null)
      await loadMedia()
    } catch (err) {
      openFeedback('Delete Failed', err.message || 'Could not delete media asset.', 'ERROR')
    } finally {
      setDeletingId(null)
    }
  }

  const project = bundle?.project
  const story = bundle?.story
  const characters = bundle?.characters || []
  const scenes = bundle?.scenes || []
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/collection"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-studio-muted hover:text-studio-text mb-2"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to My Collection
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-studio-text flex items-center gap-2.5">
              <FolderOpen className="w-7 h-7 text-studio-orange" />
              Project Media Library
            </h1>
            {storageHealth && (
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono font-semibold border ${
                  storageHealth.status === 'healthy'
                    ? 'bg-emerald-500/10 border-emerald-500/35 text-emerald-400'
                    : storageHealth.status === 'unconfigured'
                    ? 'bg-amber-500/10 border-amber-500/35 text-amber-300'
                    : 'bg-rose-500/10 border-rose-500/35 text-rose-300'
                }`}
              >
                <HardDrive className="w-3 h-3" />
                MinIO: {storageHealth.status}
              </span>
            )}
          </div>
          {project && (
            <p className="text-xs text-studio-muted mt-1">
              {project.project_name} · {total} asset{total === 1 ? '' : 's'}
            </p>
          )}
        </div>

        <button
          type="button"
          onClick={() => {
            loadProjectAndHealth()
            loadMedia()
          }}
          className="studio-btn-secondary text-xs px-4 py-2"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {project && (
        <WorkflowStepper
          projectId={projectId}
          activeStage="media"
          projectStatus={project.project_status}
          storyApproved={story?.approval_status === 'APPROVED'}
          charsApproved={characters.length > 0 && characters.every((c) => c.approval_status === 'APPROVED')}
          hasScenes={scenes.length > 0}
        />
      )}

      {/* Drag & Drop Multi-File Upload Zone */}
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setIsDragging(true)
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setIsDragging(false)
          handleFilesUpload(e.dataTransfer.files)
        }}
        className={`studio-card p-5 mb-6 border-dashed transition-all ${
          isDragging ? 'border-studio-orange bg-studio-orange/5' : ''
        }`}
      >
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-11 h-11 rounded-2xl bg-studio-orange/15 border border-studio-orange/35 flex items-center justify-center shrink-0">
              <Upload className="w-5 h-5 text-studio-orange" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-studio-text">
                Upload Media to Private MinIO Storage
              </h2>
              <p className="text-xs text-studio-muted mt-0.5">
                Drag and drop multiple images, videos, audio, or exports here, or select files.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              value={uploadCategory}
              onChange={(e) => setUploadCategory(e.target.value)}
              className="studio-input py-2 px-3 text-xs w-auto"
              aria-label="Upload category"
            >
              {CATEGORIES.filter((c) => c.id).map((cat) => (
                <option key={cat.id} value={cat.id}>
                  Category: {cat.label}
                </option>
              ))}
            </select>

            <label className={`studio-btn-primary text-xs px-4 py-2 cursor-pointer ${isUploading ? 'opacity-60 pointer-events-none' : ''}`}>
              {isUploading ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Uploading...
                </>
              ) : (
                <>
                  <Upload className="w-3.5 h-3.5" />
                  Select Files
                </>
              )}
              <input
                type="file"
                multiple
                className="hidden"
                disabled={isUploading}
                onChange={(e) => {
                  handleFilesUpload(e.target.files)
                  e.target.value = ''
                }}
              />
            </label>
          </div>
        </div>

        {uploadQueue.length > 0 && (
          <div className="mt-4 pt-3 border-t border-studio-border space-y-2">
            {uploadQueue.map((item) => (
              <div key={item.id} className="flex items-center gap-3 text-xs">
                <span className="truncate flex-1 text-studio-text font-medium">{item.name}</span>
                {item.status === 'error' ? (
                  <span className="text-rose-400 text-[11px]">{item.error}</span>
                ) : (
                  <div className="w-36 h-1.5 rounded-full bg-studio-input overflow-hidden">
                    <div
                      className="h-full bg-studio-orange transition-all"
                      style={{ width: `${item.progress}%` }}
                    />
                  </div>
                )}
                <span className="font-mono text-[11px] text-studio-muted w-10 text-right">
                  {item.status === 'error' ? 'ERR' : `${item.progress}%`}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Filters & Search Toolbar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-5">
        <div className="flex flex-wrap items-center gap-1.5">
          {MEDIA_TABS.map((tab) => (
            <button
              key={tab.id || 'all'}
              type="button"
              onClick={() => {
                setMediaType(tab.id)
                setPage(0)
              }}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all ${
                mediaType === tab.id
                  ? 'bg-studio-orange text-[#090C14]'
                  : 'bg-studio-card border border-studio-border text-studio-muted hover:text-studio-text'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-studio-subtle absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search filename..."
              className="studio-input pl-8 pr-3 py-1.5 text-xs w-44 sm:w-56"
            />
          </div>

          <select
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value)
              setPage(0)
            }}
            className="studio-input py-1.5 px-3 text-xs w-auto"
            aria-label="Filter by category"
          >
            {CATEGORIES.map((c) => (
              <option key={c.id || 'all'} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>

          <select
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value)}
            className="studio-input py-1.5 px-3 text-xs w-auto"
            aria-label="Sort order"
          >
            <option value="desc">Newest First</option>
            <option value="asc">Oldest First</option>
          </select>
        </div>
      </div>

      {error && (
        <div className="mb-5 px-4 py-3 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Content: Asset Grid + Asset Details Sidebar */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8">
          {loading ? (
            <div className="studio-card py-20 flex items-center justify-center gap-2 text-sm text-studio-muted">
              <Loader2 className="w-5 h-5 animate-spin text-studio-orange" />
              Loading media library...
            </div>
          ) : filteredAssets.length === 0 ? (
            <div className="studio-card py-16 text-center space-y-2">
              <Sparkles className="w-8 h-8 mx-auto text-studio-subtle" />
              <p className="text-sm font-bold text-studio-text">No media assets found</p>
              <p className="text-xs text-studio-muted">
                Upload files above or generate characters and scenes in the AI workflow.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
              {filteredAssets.map((asset) => {
                const url = resolveMediaUrl(
                  refreshedUrls[asset.asset_id] || asset.file_url || asset.public_url
                )
                const mType = (asset.media_type || 'image').toLowerCase()
                const isSelected = selectedAsset?.asset_id === asset.asset_id
                const category = asset.metadata?.category || 'images'

                return (
                  <div
                    key={asset.asset_id}
                    onClick={() => setSelectedAsset(asset)}
                    className={`studio-card overflow-hidden cursor-pointer transition-all group ${
                      isSelected ? 'border-studio-orange ring-1 ring-studio-orange/40' : 'hover:border-studio-borderStrong'
                    }`}
                  >
                    <div className="relative aspect-[16/10] bg-studio-input overflow-hidden flex items-center justify-center">
                      {mType === 'image' && url ? (
                        <img
                          src={url}
                          alt={asset.asset_name}
                          onError={() => handleRefreshPresignedUrl(asset)}
                          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                        />
                      ) : mType === 'video' && url ? (
                        <video
                          src={url}
                          muted
                          playsInline
                          className="w-full h-full object-cover"
                        />
                      ) : (
                        <div className="flex flex-col items-center gap-1.5 text-studio-subtle">
                          {mType === 'video' ? (
                            <Film className="w-7 h-7 text-studio-orange" />
                          ) : mType === 'audio' ? (
                            <Music className="w-7 h-7 text-studio-orange" />
                          ) : mType === 'image' ? (
                            <ImageIcon className="w-7 h-7 text-studio-orange" />
                          ) : (
                            <FileText className="w-7 h-7 text-studio-orange" />
                          )}
                          <span className="font-mono text-[10px] uppercase">{mType}</span>
                        </div>
                      )}

                      <span className="absolute top-2 left-2 px-2 py-0.5 rounded-md bg-black/75 font-mono text-[10px] font-bold text-white uppercase">
                        {mType}
                      </span>
                      <span className="absolute top-2 right-2 px-2 py-0.5 rounded-md bg-black/75 font-mono text-[10px] text-emerald-300">
                        v{asset.version || 1}
                      </span>

                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          setPreviewAsset(asset)
                        }}
                        className="absolute bottom-2 right-2 p-1.5 rounded-lg bg-black/75 text-white opacity-0 group-hover:opacity-100 transition-opacity hover:bg-studio-orange hover:text-[#090C14]"
                        title="Preview asset"
                      >
                        <Eye className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    <div className="p-3 space-y-1">
                      <p className="text-xs font-bold text-studio-text truncate">
                        {asset.asset_name}
                      </p>
                      <div className="flex items-center justify-between text-[11px] text-studio-muted">
                        <span className="font-mono truncate">{category}</span>
                        <span className="font-mono shrink-0">{formatBytes(asset.file_size_bytes)}</span>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          {/* Pagination */}
          {total > PAGE_SIZE && (
            <div className="mt-5 flex items-center justify-between text-xs text-studio-muted">
              <span>
                Page {page + 1} of {totalPages} ({total} total)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page === 0}
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  className="studio-btn-secondary px-3 py-1.5 text-xs disabled:opacity-40"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  Prev
                </button>
                <button
                  type="button"
                  disabled={page + 1 >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                  className="studio-btn-secondary px-3 py-1.5 text-xs disabled:opacity-40"
                >
                  Next
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Asset Details Panel */}
        <div className="lg:col-span-4">
          <div className="studio-card p-5 sticky top-24 space-y-4">
            <h3 className="text-sm font-bold text-studio-text border-b border-studio-border pb-3">
              Asset Details
            </h3>

            {!selectedAsset ? (
              <p className="text-xs text-studio-muted py-8 text-center">
                Select an asset from the gallery to inspect metadata, download, replace, or delete.
              </p>
            ) : (
              <>
                <div className="space-y-2 text-xs">
                  <p className="font-bold text-studio-text break-all">{selectedAsset.asset_name}</p>
                  <dl className="space-y-2 pt-2">
                    <div className="flex justify-between gap-2">
                      <dt className="text-studio-muted">Type</dt>
                      <dd className="font-mono uppercase text-studio-text">{selectedAsset.media_type}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-studio-muted">Category</dt>
                      <dd className="font-mono text-studio-text">{selectedAsset.metadata?.category || 'images'}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-studio-muted">Size</dt>
                      <dd className="font-mono text-studio-text">{formatBytes(selectedAsset.file_size_bytes)}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-studio-muted">Version</dt>
                      <dd className="font-mono text-studio-text">v{selectedAsset.version || 1}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-studio-muted">Provider</dt>
                      <dd className="font-mono text-emerald-400">{selectedAsset.storage_provider || 'local_storage'}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-studio-muted">Created</dt>
                      <dd className="text-studio-text">
                        {selectedAsset.created_at
                          ? new Date(selectedAsset.created_at).toLocaleString()
                          : '—'}
                      </dd>
                    </div>
                  </dl>
                </div>

                <div className="space-y-2 pt-3 border-t border-studio-border">
                  <button
                    type="button"
                    onClick={() => setPreviewAsset(selectedAsset)}
                    className="w-full studio-btn-primary text-xs py-2 justify-center"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    Open Preview
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownload(selectedAsset)}
                    className="w-full studio-btn-secondary text-xs py-2 justify-center"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Download
                  </button>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="studio-btn-secondary text-xs py-2 justify-center cursor-pointer">
                      <Upload className="w-3.5 h-3.5" />
                      Replace
                      <input
                        type="file"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0]
                          if (f) handleReplace(selectedAsset, f)
                          e.target.value = ''
                        }}
                      />
                    </label>
                    <button
                      type="button"
                      disabled={deletingId === selectedAsset.asset_id}
                      onClick={() => handleDelete(selectedAsset)}
                      className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl border border-rose-500/35 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20 text-xs font-semibold transition-colors disabled:opacity-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      Delete
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      <MediaPreviewModal
        asset={previewAsset}
        onClose={() => setPreviewAsset(null)}
        onDownload={handleDownload}
        onDelete={handleDelete}
        onReplaceFile={handleReplace}
      />
    </div>
  )
}
