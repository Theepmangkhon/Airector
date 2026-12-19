from pathlib import Path

from app.schemas.workflow import SceneGenerationItem
from app.services.db_repository import db_repo


MIGRATION_006 = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "006_widen_camera_state_text_columns.sql"
)


def test_migration_006_widens_only_camera_state_descriptors_to_text():
    sql = MIGRATION_006.read_text(encoding="utf-8").lower()
    assert "alter table public.camera_states" in sql
    assert "alter column camera_angle type text" in sql
    assert "alter column shot_type type text" in sql
    assert "alter column camera_axis type text" in sql

    # Non-AI enum/identifier columns must NOT be blindly converted in this migration
    for protected_col in ("job_type", "event_type", "fact_type", "reference_type", "username"):
        assert f"alter column {protected_col}" not in sql


def test_scene_generation_item_accepts_long_camera_descriptions():
    long_angle = "Low-angle dynamic tracking shot gliding slowly beside the protagonist through rain"
    long_shot = "Extreme wide establishing shot transitioning into a tight medium close-up"
    assert len(long_angle) > 50
    assert len(long_shot) > 50

    item = SceneGenerationItem(
        scene_number=1,
        chapter_number=1,
        title="Rainy Street",
        scene_description="Neon reflections on wet asphalt",
        location="Downtown Alley",
        duration_seconds=45.0,
        script_content="Plan walks under the flickering streetlamp.",
        emotion="Suspenseful",
        action_description="Walks briskly while glancing over his shoulder.",
        camera_angle=long_angle,
        camera_shot=long_shot,
    )
    assert item.camera_angle == long_angle
    assert item.camera_shot == long_shot


def test_replace_scenes_preserves_long_camera_fields_without_truncation(monkeypatch):
    long_angle = "Low-angle Dutch tilt slowly rising from wet pavement to reveal the skyline"
    long_shot = "Wide-to-medium dolly zoom capturing the character isolated in the crowd"
    assert len(long_angle) > 50
    assert len(long_shot) > 50

    captured_inserts = []

    class FakeCursor:
        def execute(self, sql, params=None):
            captured_inserts.append((sql, params))

        def fetchall(self):
            return []

        def fetchone(self):
            return None

    class FakeConn:
        def cursor(self):
            return FakeCursor()

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(db_repo, "_connect", lambda: FakeConn())
    monkeypatch.setattr(
        db_repo,
        "get_story_with_chapters",
        lambda pid: {"story_id": "story-1", "chapters": [{"chapter_id": "ch-1", "chapter_number": 1}]},
    )
    monkeypatch.setattr(
        db_repo,
        "get_characters",
        lambda sid: [{"character_id": "char-1", "character_name": "Plan"}],
    )
    monkeypatch.setattr(db_repo, "get_scenes_with_dialogues", lambda pid: [])

    db_repo.save_scenes_and_dialogues(
        "proj-1",
        [
            {
                "scene_number": 1,
                "chapter_number": 1,
                "title": "Opening",
                "scene_description": "City rain",
                "location": "Street",
                "duration_seconds": 30.0,
                "script_content": "Walks",
                "emotion": "Tense",
                "action_description": "Moves forward",
                "camera_angle": long_angle,
                "camera_shot": long_shot,
                "camera_movement": "Slow Dolly",
                "music_mood": "Atmospheric",
                "dialogues": [],
            }
        ],
    )

    camera_inserts = [
        (sql, params)
        for sql, params in captured_inserts
        if "INSERT INTO public.camera_states" in sql
    ]
    assert len(camera_inserts) == 1
    _, params = camera_inserts[0]
    assert params[2] == long_angle
    assert params[3] == long_shot
