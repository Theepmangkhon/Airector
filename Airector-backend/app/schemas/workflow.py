from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CharacterImageInput(BaseModel):
    id: Optional[str] = None
    character_name: str = ""
    image_data_url: Optional[str] = None
    asset_id: Optional[str] = None
    image_url: Optional[str] = None


class ProjectConfigInput(BaseModel):
    project_name: Optional[str] = None
    generation_mode: str = "Text to Video"
    visual_style: str = "Cinematic Style"
    target_duration_minutes: int = 10
    main_character: str = ""
    keywords: List[str] = Field(default_factory=list)
    user_prompt: str = ""
    negative_prompt: str = ""
    subtitle_enabled: bool = True
    music_enabled: bool = True
    plot_twist_enabled: bool = False
    camera_motion: str = "Auto"
    motion_strength: str = "Balanced"
    flash_genre: str = ""
    aspect_ratio: str = "16:9"
    source_image_data_url: Optional[str] = None
    character_images: List[CharacterImageInput] = Field(default_factory=list)


class ProjectUpdateInput(BaseModel):
    project_name: Optional[str] = None
    description: Optional[str] = None
    generation_mode: Optional[str] = None
    visual_style: Optional[str] = None
    target_duration_minutes: Optional[int] = None
    main_character_input: Optional[str] = None
    keywords: Optional[List[str]] = None
    user_prompt: Optional[str] = None
    negative_prompt: Optional[str] = None
    subtitle_enabled: Optional[bool] = None
    music_enabled: Optional[bool] = None
    plot_twist_enabled: Optional[bool] = None
    camera_motion: Optional[str] = None
    motion_strength: Optional[str] = None
    flash_genre: Optional[str] = None
    aspect_ratio: Optional[str] = None


class ChapterEditInput(BaseModel):
    chapter_id: str
    title: Optional[str] = None
    summary: Optional[str] = None
    content: Optional[str] = None
    mood: Optional[str] = None
    key_events: Optional[List[str]] = None


class StoryUpdateInput(BaseModel):
    title: Optional[str] = None
    tagline: Optional[str] = None
    synopsis: Optional[str] = None
    theme: Optional[str] = None
    chapters: List[ChapterEditInput] = Field(default_factory=list)


class CharacterUpdateInput(BaseModel):
    character_name: Optional[str] = None
    role: Optional[str] = None
    personality: Optional[str] = None
    background_story: Optional[str] = None
    appearance: Optional[str] = None
    costume: Optional[str] = None
    voice_profile: Optional[str] = None
    reference_image_data_url: Optional[str] = None
    reference_asset_id: Optional[str] = None
    sprite_sheet_image_data_url: Optional[str] = None
    sprite_sheet_asset_id: Optional[str] = None


class SceneUpdateInput(BaseModel):
    title: Optional[str] = None
    scene_description: Optional[str] = None
    location: Optional[str] = None
    duration_seconds: Optional[float] = None
    script_content: Optional[str] = None
    emotion: Optional[str] = None
    action_description: Optional[str] = None
    revision_note: Optional[str] = None


class CharacterGenerationItem(BaseModel):
    character_name: str
    role: str = "LEAD"
    personality: str
    background_story: str
    appearance: str
    costume: str
    voice_profile: str


class CharacterGenerationOutput(BaseModel):
    characters: List[CharacterGenerationItem] = Field(min_length=1, max_length=5)


class DialogueGenerationItem(BaseModel):
    character_name: str
    dialogue_text: str
    emotion: str = "Neutral"
    delivery_style: str = "Natural"


class SceneGenerationItem(BaseModel):
    scene_number: int
    chapter_number: int
    title: str
    scene_description: str
    location: str
    duration_seconds: float
    script_content: str
    emotion: str
    action_description: str
    camera_angle: str = "Eye-level"
    camera_shot: str = "Medium Shot"
    camera_movement: str = "Static"
    music_mood: str = "Atmospheric"
    dialogues: List[DialogueGenerationItem] = Field(default_factory=list)


class ScriptGenerationOutput(BaseModel):
    scenes: List[SceneGenerationItem] = Field(min_length=3, max_length=15)
