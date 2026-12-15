from pydantic import BaseModel, Field
from typing import List, Optional


class Chapter(BaseModel):
    chapter_number: int
    title: str
    purpose: str
    summary: str
    key_events: List[str]
    character_development: str
    ending_hook: str
    mood: str = "Mystery"


class PlotTwistChapter(BaseModel):
    chapter_number: int = Field(default=4)
    title: str
    twist_type: str
    setup: str
    revelation: str
    impact: str
    connection_to_previous_chapters: str
    ending: str


class StoryOutput(BaseModel):
    story_title: str
    tagline: str
    synopsis: str
    genre: List[str]
    main_theme: str
    world_rules: List[str] = Field(default_factory=list)

    chapters: List[Chapter] = Field(
        min_length=3,
        max_length=3,
    )

    plot_twist_chapter: Optional[PlotTwistChapter] = None

    consistency_notes: List[str] = Field(default_factory=list)
    unresolved_questions: List[str] = Field(default_factory=list)
