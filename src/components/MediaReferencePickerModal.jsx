import { useEffect, useState } from 'react'
import { Check, Image as ImageIcon, Loader2, Upload, X } from 'lucide-react'
import {
  listProjectMedia,
  resolveMediaUrl,
  uploadProjectMedia,
} from '../services/storyApi'

export default function MediaReferencePickerModal({
  open,
  projectId,
  title = 'Select Reference Image',
  category = 'references/characters',
  selectedAssetId = null,
  onSelect,
  onClose,
}) {
  const [assets, setAssets] = useState([])
  const [loading, setLoading] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')

  const loadAssets = async () => {
    if (!projectId) return
    setLoading(true)
    setError('')
    try {
      const res = await listProjectMedia(projectId, {
        mediaType: 'image',
        limit: 60,
        offset: 0,
      })
      setAssets(res.assets || [])
    } catch (err) {
      setError(err.message || 'Unable to load project media.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open && projectId) {
      loadAssets()
    }
  }, [open, projectId])

  if (!open) return null

  const handleUploadNew = async (file) => {
    if (!file || uploading) return
    setUploading(true)
    setProgress(0)
    setError('')
    try {
      const res = await uploadProjectMedia(projectId, file, {
        category,
        onProgress: setProgress,
      })
      if (res?.asset) {
        setAssets((prev) => [res.asset, ...prev])
        onSelect?.(res.asset)
        onClose?.()
      }
    } catch (err) {
      setError(err.message || 'Reference upload failed.')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 bg-black/80 backdrop-blur-md flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-3xl rounded-3xl border border-studio-border bg-studio-card shadow-studio overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 py-4 border-b border-studio-border flex items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-studio-text">{title}</h3>
            <p className="text-xs text-studio-muted">
              Choose an existing project asset or upload a new reference to MinIO.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label className="studio-btn-primary text-xs px-3.5 py-2 cursor-pointer">
              {uploading ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  {progress}%
                </>
              ) : (
                <>
                  <Upload className="w-3.5 h-3.5" />
                  Upload New
                </>
              )}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp,image/gif"
                className="hidden"
                disabled={uploading}
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) handleUploadNew(f)
                  e.target.value = ''
                }}
              />
            </label>
            <button
              type="button"
              onClick={onClose}
              className="p-2 rounded-xl text-studio-muted hover:text-studio-text hover:bg-studio-elevated"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="p-6 max-h-[65vh] overflow-y-auto">
          {error && (
            <div className="mb-4 px-4 py-2.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
              {error}
            </div>
          )}

          {loading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-sm text-studio-muted">
              <Loader2 className="w-4 h-4 animate-spin text-studio-orange" />
              Loading project assets...
            </div>
          ) : assets.length === 0 ? (
            <div className="py-12 text-center space-y-2">
              <ImageIcon className="w-8 h-8 mx-auto text-studio-subtle" />
              <p className="text-sm font-semibold text-studio-text">No image assets yet</p>
              <p className="text-xs text-studio-muted">
                Upload a reference image above to store it in this project&apos;s MinIO library.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
              {assets.map((asset) => {
                const url = resolveMediaUrl(asset.file_url || asset.public_url)
                const isSelected = selectedAssetId && asset.asset_id === selectedAssetId
                return (
                  <button
                    key={asset.asset_id}
                    type="button"
                    onClick={() => {
                      onSelect?.(asset)
                      onClose?.()
                    }}
                    className={`group relative rounded-2xl border overflow-hidden text-left transition-all ${
                      isSelected
                        ? 'border-studio-orange ring-2 ring-studio-orange/40'
                        : 'border-studio-border hover:border-studio-borderStrong'
                    }`}
                  >
                    <div className="aspect-square bg-studio-input overflow-hidden">
                      {url ? (
                        <img
                          src={url}
                          alt={asset.asset_name}
                          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                        />
                      ) : (
                        <div className="w-full h-full flex items-center justify-center">
                          <ImageIcon className="w-6 h-6 text-studio-subtle" />
                        </div>
                      )}
                    </div>
                    {isSelected && (
                      <span className="absolute top-2 right-2 w-6 h-6 rounded-full bg-studio-orange text-[#090C14] flex items-center justify-center">
                        <Check className="w-3.5 h-3.5" />
                      </span>
                    )}
                    <div className="p-2 bg-studio-card/95">
                      <p className="text-[11px] font-semibold text-studio-text truncate">
                        {asset.asset_name}
                      </p>
                      <p className="text-[10px] font-mono text-studio-muted truncate">
                        {asset.metadata?.category || 'images'}
                      </p>
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
