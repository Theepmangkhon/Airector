-- Additive-only migration for MinIO Object Storage integration (004_minio_media_assets.sql)
-- Reuses existing public.media_assets table, preserving all existing local_storage rows,
-- foreign keys (project_id -> projects, job_id -> generation_jobs), and constraints.

ALTER TABLE public.media_assets
  ADD COLUMN IF NOT EXISTS storage_provider varchar(32) NOT NULL DEFAULT 'local_storage',
  ADD COLUMN IF NOT EXISTS asset_status varchar(32) NOT NULL DEFAULT 'READY',
  ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS updated_at timestamp without time zone NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS idx_media_assets_job_id
  ON public.media_assets (job_id);

CREATE INDEX IF NOT EXISTS idx_media_assets_project_provider
  ON public.media_assets (project_id, storage_provider);
