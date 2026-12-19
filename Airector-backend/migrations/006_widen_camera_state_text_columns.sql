-- Migration 006: Widen AI-generated camera descriptor columns in public.camera_states
-- Root cause: SCRIPT_GENERATION inserts AI-generated camera_angle and camera_shot
-- strings into public.camera_states, which previously used character varying(50)
-- and failed with PostgreSQL error 22001 ("value too long for type character varying(50)").
--
-- In PostgreSQL, altering varchar(N) -> text is metadata-only (no table rewrite),
-- preserves all existing rows, relationships, indexes, and project isolation,
-- and prevents silent truncation of AI-generated camera descriptions.
--
-- Identifier/status/enum VARCHAR(50) columns (generation_jobs.job_type,
-- job_events.event_type, story_facts.fact_type, token_transactions.reference_type,
-- users.username) are intentionally left unchanged.

ALTER TABLE public.camera_states
  ALTER COLUMN camera_angle TYPE text,
  ALTER COLUMN shot_type TYPE text,
  ALTER COLUMN camera_axis TYPE text;
