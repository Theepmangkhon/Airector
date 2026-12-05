
from pydantic import BaseModel, Field
from typing import List, Dict, Any


class StoryRequest(BaseModel):

    keywords: List[str] = Field(
        min_length=1,
        description="Story genres, tones, themes and elements"
    )

    main_character: Dict[str, Any] = Field(
        min_length=1,
        description="Main character information"
    )

    prompt: str = Field(
        min_length=1,
        description="User story instructions"
    )

    negative_prompt: str = Field(
        default="",
        description="Elements the user wants to avoid"
    )
