from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class CharacterReferenceInput(BaseModel):
    name: str
    role: str = "LEAD"
    description: str = ""
    reference_image_url: Optional[str] = None
    sprite_sheet_image_url: Optional[str] = None


class ActIllustrationRequest(BaseModel):
    project_id: str = Field(min_length=1)
    act_index: int = Field(ge=0)
    act_number: int = Field(ge=1)
    act_title: str = Field(min_length=1)
    story_title: str = ""
    story_summary: str = Field(min_length=1)
    key_events: List[str] = Field(default_factory=list)
    mood: Optional[str] = None
    visual_style: str = "Cinematic"
    negative_prompt: str = ""
    characters: List[CharacterReferenceInput] = Field(default_factory=list)
    previous_acts_context: List[str] = Field(default_factory=list)


JobStatusType = Literal["queued", "processing", "completed", "failed"]


class ActImageJobResponse(BaseModel):
    job_id: str
    project_id: str
    act_index: int
    act_number: int
    act_title: str
    status: JobStatusType
    progress_percent: int = 0
    ai_provider: str = "gemini"
    model_name: str = ""
    image_url: Optional[str] = None
    asset_id: Optional[str] = None
    prompt_used: Optional[str] = None
    mood: Optional[str] = None
    visual_composition: Optional[str] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    created_at: str
    updated_at: str


class ActPersistedState(BaseModel):
    act_index: int
    act_number: int
    act_title: str
    status: JobStatusType
    image_url: Optional[str] = None
    asset_id: Optional[str] = None
    job_id: Optional[str] = None
    prompt_used: Optional[str] = None
    mood: Optional[str] = None
    visual_composition: Optional[str] = None
    error_message: Optional[str] = None
    updated_at: str


class ProjectActIllustrationsResponse(BaseModel):
    project_id: str
    acts: List[ActPersistedState] = Field(default_factory=list)
