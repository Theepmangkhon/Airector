-- Additive-only migration for Character Sprite Sheet & Multi-Image Reference support
-- (005_character_sprite_sheet_and_project_refs.sql)
-- Preserves all existing tables, rows, foreign keys, and constraints.

-- 1. Add Sprite Sheet reference columns to public.characters
ALTER TABLE public.characters
  ADD COLUMN IF NOT EXISTS sprite_sheet_asset_id uuid NULL REFERENCES public.media_assets(asset_id),
  ADD COLUMN IF NOT EXISTS sprite_sheet_image_url text NULL;

CREATE INDEX IF NOT EXISTS idx_characters_sprite_sheet_asset_id
  ON public.characters (sprite_sheet_asset_id);

-- 2. Note: Project-level Image-to-Video character reference images (1-5 per project)
-- are stored as real rows in public.media_assets (category = 'references/characters',
-- isolated by users/{user_id}/projects/{project_id}/references/characters/...) and
-- referenced via public.projects.config_json -> 'character_references' JSON array:
--   [{ "id": "...", "character_name": "...", "asset_id": "...", "image_url": "...", "order": 0 }]
-- Existing single-image columns (source_image_asset_id, thumbnail_url) remain synced
-- with the first reference image for backwards compatibility.
