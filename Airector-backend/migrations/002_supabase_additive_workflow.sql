-- Additive-only migration for Supabase PostgreSQL (002_supabase_additive_workflow.sql)
-- Preserves all existing tables, data, enums, foreign keys, and RLS policies.
-- Never uses DROP, TRUNCATE, or destructive ALTER statements.

-- 1. projects: workflow state, dynamic config JSON, final video refs, error tracking
ALTER TABLE public.projects
  ADD COLUMN IF NOT EXISTS workflow_stage varchar(64) NOT NULL DEFAULT 'DRAFT',
  ADD COLUMN IF NOT EXISTS config_json jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS final_video_asset_id uuid NULL REFERENCES public.media_assets(asset_id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS final_video_url text NULL,
  ADD COLUMN IF NOT EXISTS error_message text NULL;

CREATE INDEX IF NOT EXISTS idx_projects_workflow_stage
  ON public.projects (workflow_stage);

-- 2. stories: narrative fields & raw structured payload
ALTER TABLE public.stories
  ADD COLUMN IF NOT EXISTS core_conflict text NULL,
  ADD COLUMN IF NOT EXISTS climax text NULL,
  ADD COLUMN IF NOT EXISTS ending text NULL,
  ADD COLUMN IF NOT EXISTS raw_payload jsonb NULL;

-- 3. chapters: act-by-act mood, key events, visual cues, and illustration tracking
ALTER TABLE public.chapters
  ADD COLUMN IF NOT EXISTS mood varchar(64) NULL,
  ADD COLUMN IF NOT EXISTS key_events jsonb NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS visual_cues text NULL,
  ADD COLUMN IF NOT EXISTS illustration_asset_id uuid NULL REFERENCES public.media_assets(asset_id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS illustration_url text NULL,
  ADD COLUMN IF NOT EXISTS illustration_status varchar(32) NOT NULL DEFAULT 'idle',
  ADD COLUMN IF NOT EXISTS illustration_error text NULL,
  ADD COLUMN IF NOT EXISTS illustration_prompt text NULL;

-- 4. characters: role, visual consistency features, reference image URL
ALTER TABLE public.characters
  ADD COLUMN IF NOT EXISTS role varchar(64) NULL,
  ADD COLUMN IF NOT EXISTS visual_features text NULL,
  ADD COLUMN IF NOT EXISTS reference_image_url text NULL;

-- 5. scenes: scene prompts, media refs, production status
ALTER TABLE public.scenes
  ADD COLUMN IF NOT EXISTS image_prompt text NULL,
  ADD COLUMN IF NOT EXISTS video_prompt text NULL,
  ADD COLUMN IF NOT EXISTS image_asset_id uuid NULL REFERENCES public.media_assets(asset_id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS image_url text NULL,
  ADD COLUMN IF NOT EXISTS video_asset_id uuid NULL REFERENCES public.media_assets(asset_id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS video_url text NULL,
  ADD COLUMN IF NOT EXISTS production_status varchar(32) NOT NULL DEFAULT 'pending';

-- 6. dialogues: optional speaker label alongside character_id FK
ALTER TABLE public.dialogues
  ADD COLUMN IF NOT EXISTS speaker_name varchar(120) NULL;

-- 7. generation_jobs: structured result payload & workflow stage
ALTER TABLE public.generation_jobs
  ADD COLUMN IF NOT EXISTS result_payload jsonb NULL,
  ADD COLUMN IF NOT EXISTS stage varchar(64) NULL;

CREATE INDEX IF NOT EXISTS idx_generation_jobs_project_type
  ON public.generation_jobs (project_id, job_type);

-- 8. media_assets: public/playback URL and asset metadata JSON
ALTER TABLE public.media_assets
  ADD COLUMN IF NOT EXISTS public_url text NULL,
  ADD COLUMN IF NOT EXISTS metadata_json jsonb NULL;

CREATE INDEX IF NOT EXISTS idx_media_assets_project_type
  ON public.media_assets (project_id, media_type);
