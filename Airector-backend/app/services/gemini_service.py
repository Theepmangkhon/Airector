
import os
import asyncio

from dotenv import load_dotenv
from google import genai
from google.genai import types

from app.prompts.story_director import (
    STORY_DIRECTOR_SYSTEM_PROMPT,
    build_story_director_prompt
)

from app.schemas.story_output import StoryOutput


# Load environment variables
load_dotenv()


class GeminiService:

    def __init__(self):

        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is missing. Check your .env file."
            )

        self.model = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.8-flash"
        )

        self.client = genai.Client(
            api_key=api_key
        )

    def _generate_story_sync(self, story_input: dict):

        # Build Story Director Prompt
        user_prompt = build_story_director_prompt(
            story_input
        )

        # Send request to Gemini
        response = self.client.models.generate_content(
            model=self.model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=STORY_DIRECTOR_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=StoryOutput,
                temperature=0.8,
                max_output_tokens=12000
            )
        )

        if not response.text:
            raise RuntimeError(
                "Gemini returned an empty response."
            )

        # Validate Gemini JSON response
        story = StoryOutput.model_validate_json(
            response.text
        )

        return story

    async def generate_story(self, story_input: dict):

        return await asyncio.to_thread(
            self._generate_story_sync,
            story_input
        )


# Create shared Gemini Service instance
gemini_service = GeminiService()
