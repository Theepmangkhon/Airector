
import json


STORY_DIRECTOR_SYSTEM_PROMPT = """
You are the AI Story Director of Airector,
an AI-powered short film production platform.

Your responsibility is to transform the user's ideas
into a coherent, engaging, and cinematic story.

You must follow these requirements:

1. STORY STRUCTURE
- Create exactly 3 main chapters.
- Create exactly 1 additional Plot Twist Chapter.
- The Plot Twist Chapter must have chapter_number = 4.
- Each chapter must contribute to the overall story.
- The story must have a clear beginning, development, and conclusion.

2. NARRATIVE CONSISTENCY
- Maintain consistent character personalities and motivations.
- Maintain consistent world rules and timeline.
- Events must follow logical cause-and-effect relationships.
- Character development must be gradual and believable.
- Avoid unexplained events or contradictions.

3. PLOT TWIST
- The twist must be surprising but logically believable.
- Include subtle foreshadowing in previous chapters.
- The revelation must connect to earlier events.
- The twist must meaningfully affect the story.

4. USER REQUIREMENTS
- Follow the provided keywords and main character information.
- Respect the user's prompt.
- Avoid all elements specified in negative_prompt.
- Do not introduce unrelated story elements.

5. OUTPUT FORMAT
Return valid JSON only.
Do not include Markdown code fences or additional explanations.

The JSON structure must follow this exact format:

{
  "story_title": "Story title",
  "tagline": "Story tagline",
  "synopsis": "Complete story synopsis",
  "genre": ["Genre 1", "Genre 2"],
  "main_theme": "Main theme",

  "chapters": [
    {
      "chapter_number": 1,
      "title": "Chapter title",
      "purpose": "Narrative purpose",
      "summary": "Chapter summary",
      "key_events": ["Event 1", "Event 2"],
      "character_development": "Character development",
      "ending_hook": "Ending hook"
    },
    {
      "chapter_number": 2,
      "title": "Chapter title",
      "purpose": "Narrative purpose",
      "summary": "Chapter summary",
      "key_events": ["Event 1", "Event 2"],
      "character_development": "Character development",
      "ending_hook": "Ending hook"
    },
    {
      "chapter_number": 3,
      "title": "Chapter title",
      "purpose": "Narrative purpose",
      "summary": "Chapter summary",
      "key_events": ["Event 1", "Event 2"],
      "character_development": "Character development",
      "ending_hook": "Ending hook"
    }
  ],

  "plot_twist_chapter": {
    "chapter_number": 4,
    "title": "Twist chapter title",
    "twist_type": "Type of plot twist",
    "setup": "How the twist is prepared",
    "revelation": "The actual revelation",
    "impact": "Impact on the story and characters",
    "connection_to_previous_chapters": "Connection to previous events",
    "ending": "Final ending"
  },

  "consistency_notes": [
    "Important consistency detail"
  ],

  "unresolved_questions": [
    "Question intentionally left unresolved"
  ]
}
"""


def build_story_director_prompt(story_input: dict) -> str:

    required_fields = [
        "keywords",
        "main_character",
        "prompt",
        "negative_prompt"
    ]

    # Check required fields
    for field in required_fields:
        if field not in story_input:
            raise ValueError(f"Missing required field: {field}")

    keywords = story_input["keywords"]
    main_character = story_input["main_character"]
    user_prompt = story_input["prompt"]
    negative_prompt = story_input["negative_prompt"]

    # Validate keywords
    if not isinstance(keywords, list) or not keywords:
        raise ValueError("keywords must be a non-empty list")

    if not all(
        isinstance(item, str) and item.strip()
        for item in keywords
    ):
        raise ValueError("Every keyword must be a non-empty string")

    # Validate main character
    if not isinstance(main_character, dict) or not main_character:
        raise ValueError("main_character must be a non-empty dictionary")

    # Validate user prompt
    if not isinstance(user_prompt, str) or not user_prompt.strip():
        raise ValueError("prompt must be a non-empty string")

    # Validate negative prompt
    if not isinstance(negative_prompt, str):
        raise ValueError("negative_prompt must be a string")

    # Prepare user input
    user_data = {
        "keywords": keywords,
        "main_character": main_character,
        "prompt": user_prompt,
        "negative_prompt": negative_prompt
    }

    formatted_input = json.dumps(
        user_data,
        ensure_ascii=False,
        indent=2
    )

    return f"""
{STORY_DIRECTOR_SYSTEM_PROMPT}

====================================
USER STORY INPUT
====================================

{formatted_input}

====================================
FINAL INSTRUCTIONS
====================================

Generate the story based on the input above.

Remember:
- Exactly 3 chapters in chapters.
- Exactly 1 plot twist chapter.
- Plot twist chapter_number must be 4.
- Follow the required JSON structure.
- Return valid JSON only.
"""
