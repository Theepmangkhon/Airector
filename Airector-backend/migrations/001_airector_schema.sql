-- Airector Database Schema Migration (PostgreSQL / Supabase compatible)
-- Aligned with Database_design_revised.pdf and Database - Main.png

CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    description TEXT DEFAULT '',
    project_status TEXT NOT NULL DEFAULT 'DRAFT',
    generation_mode TEXT NOT NULL DEFAULT 'Text to Video',
    visual_style TEXT NOT NULL DEFAULT 'Cinematic Style',
    target_duration_minutes INTEGER NOT NULL DEFAULT 10,
    max_duration_minutes REAL NOT NULL DEFAULT 11.5,
    genre TEXT DEFAULT '',
    mood TEXT DEFAULT '',
    user_prompt TEXT NOT NULL DEFAULT '',
    negative_prompt TEXT DEFAULT '',
    keywords_json TEXT NOT NULL DEFAULT '[]',
    main_character_input TEXT DEFAULT '',
    subtitle_enabled INTEGER NOT NULL DEFAULT 1,
    music_enabled INTEGER NOT NULL DEFAULT 1,
    plot_twist_enabled INTEGER NOT NULL DEFAULT 0,
    camera_motion TEXT DEFAULT 'Auto',
    motion_strength TEXT DEFAULT 'Balanced',
    flash_genre TEXT DEFAULT '',
    aspect_ratio TEXT NOT NULL DEFAULT '16:9',
    source_image_asset_id TEXT,
    thumbnail_url TEXT,
    failed_stage TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_projects_user_id ON projects(user_id);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(project_status);

CREATE TABLE IF NOT EXISTS stories (
    story_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    tagline TEXT DEFAULT '',
    synopsis TEXT NOT NULL DEFAULT '',
    theme TEXT DEFAULT '',
    genre_json TEXT NOT NULL DEFAULT '[]',
    world_rules_json TEXT NOT NULL DEFAULT '[]',
    plot_content_json TEXT NOT NULL DEFAULT '{}',
    version INTEGER NOT NULL DEFAULT 1,
    approval_status TEXT NOT NULL DEFAULT 'PENDING',
    approved_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_stories_project_id ON stories(project_id);

CREATE TABLE IF NOT EXISTS chapters (
    chapter_id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES stories(story_id) ON DELETE CASCADE,
    chapter_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    purpose TEXT DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    key_events_json TEXT NOT NULL DEFAULT '[]',
    character_development TEXT DEFAULT '',
    ending_hook TEXT DEFAULT '',
    mood TEXT DEFAULT 'Mystery',
    content TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    image_asset_id TEXT,
    image_url TEXT,
    visual_composition TEXT,
    prompt_used TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chapters_story_id ON chapters(story_id);

CREATE TABLE IF NOT EXISTS characters (
    character_id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES stories(story_id) ON DELETE CASCADE,
    character_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'LEAD',
    personality TEXT DEFAULT '',
    background_story TEXT DEFAULT '',
    appearance TEXT DEFAULT '',
    costume TEXT DEFAULT '',
    voice_profile TEXT DEFAULT '',
    reference_asset_id TEXT,
    reference_image_url TEXT,
    approval_status TEXT NOT NULL DEFAULT 'PENDING',
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_characters_story_id ON characters(story_id);

CREATE TABLE IF NOT EXISTS scenes (
    scene_id TEXT PRIMARY KEY,
    chapter_id TEXT REFERENCES chapters(chapter_id) ON DELETE CASCADE,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    scene_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    scene_description TEXT NOT NULL DEFAULT '',
    location TEXT DEFAULT '',
    start_time_seconds REAL NOT NULL DEFAULT 0,
    duration_seconds REAL NOT NULL DEFAULT 60,
    script_content TEXT DEFAULT '',
    emotion TEXT DEFAULT 'Neutral',
    action_description TEXT DEFAULT '',
    camera_angle TEXT DEFAULT 'Eye-level',
    camera_shot TEXT DEFAULT 'Medium Shot',
    camera_movement TEXT DEFAULT 'Static',
    music_mood TEXT DEFAULT 'Atmospheric',
    previous_scene_id TEXT,
    image_asset_id TEXT,
    image_url TEXT,
    video_asset_id TEXT,
    video_url TEXT,
    generation_status TEXT NOT NULL DEFAULT 'PENDING',
    approval_status TEXT NOT NULL DEFAULT 'APPROVED',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_scenes_project_id ON scenes(project_id);

CREATE TABLE IF NOT EXISTS dialogues (
    dialogue_id TEXT PRIMARY KEY,
    scene_id TEXT NOT NULL REFERENCES scenes(scene_id) ON DELETE CASCADE,
    character_id TEXT,
    character_name TEXT NOT NULL,
    dialogue_text TEXT NOT NULL,
    emotion TEXT DEFAULT 'Neutral',
    delivery_style TEXT DEFAULT 'Natural',
    sequence_number INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dialogues_scene_id ON dialogues(scene_id);

CREATE TABLE IF NOT EXISTS generation_jobs (
    job_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    scene_id TEXT,
    chapter_id TEXT,
    character_id TEXT,
    job_type TEXT NOT NULL,
    provider_name TEXT NOT NULL DEFAULT 'gemini',
    provider_job_id TEXT,
    job_status TEXT NOT NULL DEFAULT 'QUEUED',
    progress_percent INTEGER NOT NULL DEFAULT 0,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    input_payload_json TEXT NOT NULL DEFAULT '{}',
    output_payload_json TEXT NOT NULL DEFAULT '{}',
    error_code TEXT,
    error_message TEXT,
    started_at TEXT,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_generation_jobs_project_id ON generation_jobs(project_id);
CREATE INDEX IF NOT EXISTS idx_generation_jobs_status ON generation_jobs(job_status);

CREATE TABLE IF NOT EXISTS job_events (
    event_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES generation_jobs(job_id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    event_message TEXT NOT NULL,
    event_data_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_job_events_job_id ON job_events(job_id);

CREATE TABLE IF NOT EXISTS media_assets (
    asset_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    job_id TEXT,
    media_type TEXT NOT NULL,
    asset_name TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    storage_provider TEXT NOT NULL DEFAULT 'local_storage',
    bucket_name TEXT NOT NULL DEFAULT 'airector-media',
    object_key TEXT NOT NULL,
    file_url TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    duration_seconds REAL,
    width INTEGER,
    height INTEGER,
    aspect_ratio TEXT DEFAULT '16:9',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    visibility TEXT NOT NULL DEFAULT 'PRIVATE',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_media_assets_project_id ON media_assets(project_id);
