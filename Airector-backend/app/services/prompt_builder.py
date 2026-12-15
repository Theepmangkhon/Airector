from typing import Any, Dict, List

BASE_SYSTEM_PROMPT = """You are the AI Story Director of Airector, an AI-powered short film production platform.
Your responsibility is to transform the user's configuration and story idea into a coherent, cinematic short film blueprint.
Return valid JSON only without Markdown code fences."""

STYLE_PROMPT_INSTRUCTIONS = {
    "Cinematic Style": (
        "Generate cinematic visuals with realistic lighting, dramatic camera composition, "
        "film-like color grading, and atmospheric depth."
    ),
    "3D Cartoon": (
        "Generate detailed 3D cartoon visuals with expressive characters, stylized proportions, "
        "soft volumetric shaders, and consistent 3D visual design."
    ),
    "Niji Style": (
        "Generate anime-inspired visuals with detailed character illustrations, luminous skies, "
        "clean linework, and expressive painted environments."
    ),
    "2D Cartoon": (
        "Generate hand-crafted 2D animated visuals with bold silhouettes, expressive ink-and-paint linework, "
        "and painterly theatrical backgrounds."
    ),
    "Other": (
        "Follow the user's own stylistic cues consistently across every chapter and scene."
    ),
}

MODE_INSTRUCTIONS = {
    "Text to Video": "Build a complete multi-act narrative directly from the user's story premise.",
    "Image to Video": "Anchor the opening setting and mood to the user's reference frame and expand its motion into a cohesive short film.",
    "Flash Generate": "Rapidly synthesize an original, high-impact short film blueprint tailored to the selected genre seed.",
}

DURATION_GUIDANCE = {
    10: "Target runtime: 10 minutes (max 11.5 minutes / 115% limit). Keep pacing tight across ~6 concise scenes.",
    30: "Target runtime: 30 minutes (max 34.5 minutes / 115% limit). Develop rich character arcs and rising tension across ~9 scenes.",
    60: "Target runtime: 60 minutes (max 69.0 minutes / 115% limit). Build an expansive three-act featurette with layered subplots across ~12 scenes.",
}


class DynamicPromptGenerator:
    """
    Modular prompt generator that composes ONLY selected configuration directives,
    keeps system instructions cleanly separated from user input, and produces a live preview.
    """

    @staticmethod
    def build_story_prompt(config: Dict[str, Any]) -> Dict[str, Any]:
        mode = config["generation_mode"]
        style = config["visual_style"]
        duration_min = config["target_duration_minutes"]
        max_min = config["max_duration_minutes"]
        keywords: List[str] = config["keywords"]
        main_character = config["main_character"]
        user_prompt = config["user_prompt"]
        negative_prompt = config["negative_prompt"]
        prod_cfg = config["production_config"]
        plot_twist_enabled = prod_cfg["plot_twist_enabled"]

        active_directives: List[Dict[str, str]] = []

        # 1. Mode directive
        mode_instr = MODE_INSTRUCTIONS[mode]
        active_directives.append({"category": "Generation Mode", "label": mode, "instruction": mode_instr})

        # 2. Style directive (only selected style)
        style_instr = STYLE_PROMPT_INSTRUCTIONS.get(style, STYLE_PROMPT_INSTRUCTIONS["Other"])
        active_directives.append({"category": "Visual Style", "label": style, "instruction": style_instr})

        # 3. Duration & 115% limit directive
        duration_instr = DURATION_GUIDANCE[duration_min]
        active_directives.append({
            "category": "Duration & Allocation",
            "label": f"{duration_min} Min (Max {max_min} Min / 115%)",
            "instruction": duration_instr,
        })

        # 4. Optional Flash Genre (only if Flash mode and genre provided)
        flash_genre = config.get("flash_genre")
        if mode == "Flash Generate" and flash_genre:
            active_directives.append({
                "category": "Flash Genre",
                "label": flash_genre,
                "instruction": f"Anchor narrative tone and pacing to the '{flash_genre}' genre.",
            })

        # 5. Optional Image-to-Video motion cues (only if Image to Video)
        if mode == "Image to Video":
            cam = prod_cfg["camera_motion"]
            strength = prod_cfg["motion_strength"]
            active_directives.append({
                "category": "Image Motion",
                "label": f"{cam} · {strength}",
                "instruction": f"Incorporate {cam} camera movement with {strength.lower()} motion intensity.",
            })

        # 6. Conditional Plot Twist directive (ONLY when enabled)
        if plot_twist_enabled:
            twist_instr = (
                "Plot Twist ENABLED: Develop a meaningful, logically foreshadowed Plot Twist Chapter (chapter_number = 4) "
                "that connects to earlier clues and transforms the ending."
            )
            active_directives.append({
                "category": "Plot Twist",
                "label": "Enabled",
                "instruction": twist_instr,
            })
            structure_rules = (
                "- Create exactly 3 main chapters in `chapters`.\n"
                "- Create `plot_twist_chapter` (chapter_number = 4) with a surprising yet believable revelation."
            )
        else:
            structure_rules = (
                "- Create exactly 3 main chapters in `chapters` with a complete beginning, climax, and resolution.\n"
                "- Set `plot_twist_chapter` to null (Plot Twist is disabled for this project)."
            )

        # Build clean system prompt (strictly system-level directives)
        directive_lines = "\n".join(
            f"- [{d['category']} - {d['label']}]: {d['instruction']}"
            for d in active_directives
        )

        system_prompt = f"""{BASE_SYSTEM_PROMPT}

ACTIVE CONFIGURATION DIRECTIVES:
{directive_lines}

STORY STRUCTURE RULES:
{structure_rules}
- Maintain strict continuity of character names, personalities, world rules, and timeline.
- Reflect the selected Visual Style in scene descriptions and atmosphere.

OUTPUT JSON SCHEMA:
{{
  "story_title": "Story title",
  "tagline": "Short tagline",
  "synopsis": "Complete synopsis",
  "genre": ["Genre 1"],
  "main_theme": "Main theme",
  "world_rules": ["World rule 1"],
  "chapters": [
    {{
      "chapter_number": 1,
      "title": "Chapter title",
      "purpose": "Narrative purpose",
      "summary": "Chapter summary",
      "key_events": ["Event 1", "Event 2"],
      "character_development": "Character arc",
      "ending_hook": "Ending hook",
      "mood": "Dark | Mystery | Action | Emotional | Romantic"
    }}
  ],
  "plot_twist_chapter": null or {{
    "chapter_number": 4,
    "title": "Twist title",
    "twist_type": "Type of twist",
    "setup": "Setup",
    "revelation": "Revelation",
    "impact": "Impact",
    "connection_to_previous_chapters": "Connection",
    "ending": "Final ending"
  }},
  "consistency_notes": ["Consistency note"],
  "unresolved_questions": []
}}"""

        # Build isolated user-input payload (never mixed into system rules)
        user_sections = [f"STORY PREMISE:\n{user_prompt or 'Create a compelling short film.'}"]
        if main_character:
            user_sections.append(f"MAIN CHARACTER REFERENCE:\n{main_character}")
        if keywords:
            user_sections.append(f"KEYWORDS TO INCORPORATE:\n{', '.join(keywords)}")
        if negative_prompt:
            user_sections.append(f"NEGATIVE CONSTRAINTS (EXCLUDE):\n{negative_prompt}")

        user_message = "\n\n".join(user_sections)

        return {
            "system_prompt": system_prompt,
            "user_prompt": user_message,
            "active_directives": active_directives,
            "production_config": prod_cfg,
            "preview_text": f"=== SYSTEM DIRECTIVES ===\n{directive_lines}\n\n=== USER INPUT ===\n{user_message}",
        }
