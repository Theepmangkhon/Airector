import { useEffect, useState } from 'react'
import {
  Download,
  FileText,
  Film,
  Image as ImageIcon,
  Music,
  RefreshCw,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { getMediaDownloadUrl, resolveMediaUrl } from '../services/storyApi'

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export default function MediaPreviewModal({
  asset,
  onClose,
  onDownload,
  onDelete,
  onReplaceFile,
}) {
  const [activeUrl, setActiveUrl] = useState(null)
  const [refreshing, setRefreshing] = useState(false)
  const [loadError, setLoadError] = useState('')

  useEffect(() => {
    setActiveUrl(resolveMediaUrl(asset?.file_url || asset?.public_url))
    setLoadError('')
  }, [asset])

  useEffect(() => {
    if (!asset) return
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [asset, onClose])

  if (!asset) return null

  const mediaType = (asset.media_type || 'image').toLowerCase()
  const category = asset.metadata?.category || 'images'
  const version = asset.version || 1

  const handleRefreshUrl = async () => {
    setRefreshing(true)
    setLoadError('')
    try {
      const res = await getMediaDownloadUrl(asset.asset_id)
      if (res?.download_url) {
        setActiveUrl(resolveMediaUrl(res.download_url))
      }
    } catch (err) {
      setLoadError(err.message || 'Unable to refresh presigned URL.')
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 bg-black/85 backdrop-blur-xl flex items-center justify-center p-4 sm:p-8"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-5xl rounded-3xl border border-white/15 bg-[#090F20]/95 backdrop-blur-2xl shadow-[0_30px_100px_rgba(0,0,0,0.8)] overflow-hidden flex flex-col lg:flex-row"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Media Viewport */}
        <div className="flex-1 bg-black/60 flex items-center justify-center min-h-[320px] max-h-[75vh] p-4 relative">
          {mediaType === 'image' && activeUrl ? (
            <img
              src={activeUrl}
              alt={asset.asset_name}
              onError={handleRefreshUrl}
              className="max-h-[68vh] w-auto object-contain rounded-xl"
            />
          ) : mediaType === 'video' && activeUrl ? (
            <video
              key={activeUrl}
              src={activeUrl}
              controls
              playsInline
              onError={handleRefreshUrl}
              className="max-h-[68vh] w-full rounded-xl bg-black"
            />
          ) : mediaType === 'audio' && activeUrl ? (
            <div className="w-full max-w-md p-6 rounded-2xl bg-studio-card/90 border border-studio-border text-center space-y-4">
              <div className="w-14 h-14 mx-auto rounded-2xl bg-studio-orange/15 border border-studio-orange/35 flex items-center justify-center">
                <Music className="w-7 h-7 text-studio-orange" />
              </div>
              <p className="text-sm font-semibold text-white truncate">{asset.asset_name}</p>
              <audio key={activeUrl} src={activeUrl} controls className="w-full" />
            </div>
          ) : (
            <div className="text-center space-y-3 p-6">
              <div className="w-14 h-14 mx-auto rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center">
                {mediaType === 'video' ? (
                  <Film className="w-7 h-7 text-studio-orange" />
                ) : mediaType === 'image' ? (
                  <ImageIcon className="w-7 h-7 text-studio-orange" />
                ) : (
                  <FileText className="w-7 h-7 text-studio-orange" />
                )}
              </div>
              <p className="text-sm font-semibold text-white">{asset.asset_name}</p>
              <p className="text-xs text-white/60">
                {loadError || 'Preview unavailable for this file type. Use Download or Refresh URL.'}
              </p>
            </div>
          )}
        </div>

        {/* Metadata & Actions Sidebar */}
        <div className="w-full lg:w-80 border-t lg:border-t-0 lg:border-l border-white/10 p-5 flex flex-col justify-between gap-5">
          <div className="space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <span className="inline-flex items-center px-2 py-0.5 rounded-md font-mono text-[10px] font-bold uppercase bg-studio-orange/20 border border-studio-orange/40 text-studio-orange">
                  {mediaType} · v{version}
                </span>
                <h3 className="text-sm font-bold text-white mt-2 break-all">
                  {asset.asset_name}
                </h3>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="p-1.5 rounded-lg text-white/60 hover:text-white hover:bg-white/10"
                aria-label="Close preview"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <dl className="space-y-2.5 text-xs border-t border-white/10 pt-3">
              <div className="flex justify-between gap-2">
                <dt className="text-white/50">Category</dt>
                <dd className="font-mono text-white/90">{category}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-white/50">MIME Type</dt>
                <dd className="font-mono text-white/90">{asset.mime_type || '—'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-white/50">File Size</dt>
                <dd className="font-mono text-white/90">{formatBytes(asset.file_size_bytes)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-white/50">Storage</dt>
                <dd className="font-mono text-emerald-400">{asset.storage_provider || 'minio'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-white/50">Created</dt>
                <dd className="text-white/80">
                  {asset.created_at ? new Date(asset.created_at).toLocaleString() : '—'}
                </dd>
              </div>
            </dl>
          </div>

          <div className="space-y-2 pt-3 border-t border-white/10">
            <button
              type="button"
              onClick={handleRefreshUrl}
              disabled={refreshing}
              className="w-full studio-btn-secondary text-xs py-2 justify-center"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              Refresh Presigned URL
            </button>

            <button
              type="button"
              onClick={() => onDownload?.(asset)}
              className="w-full studio-btn-primary text-xs py-2 justify-center"
            >
              <Download className="w-3.5 h-3.5" />
              Download Asset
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
                    if (f) onReplaceFile?.(asset, f)
                    e.target.value = ''
                  }}
                />
              </label>
              <button
                type="button"
                onClick={() => onDelete?.(asset)}
                className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl border border-rose-500/35 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20 text-xs font-semibold transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Delete
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
