
from pydantic import BaseModel, Field
from typing import List


# ==============================
# Chapter Model
# ==============================

class Chapter(BaseModel):
    chapter_number: int
    title: str
    purpose: str
    summary: str
    key_events: List[str]
    character_development: str
    ending_hook: str


# ==============================
# Plot Twist Model
# ==============================

class PlotTwistChapter(BaseModel):
    chapter_number: int = Field(default=4)
    title: str
    twist_type: str
    setup: str
    revelation: str
    impact: str
    connection_to_previous_chapters: str
    ending: str


# ==============================
# Complete Story Model
# ==============================

class StoryOutput(BaseModel):
    story_title: str
    tagline: str
    synopsis: str
    genre: List[str]
    main_theme: str

    chapters: List[Chapter] = Field(
        min_length=3,
        max_length=3
    )

    plot_twist_chapter: PlotTwistChapter

    consistency_notes: List[str]
    unresolved_questions: List[str]
