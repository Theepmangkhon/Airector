import asyncio
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.routers.account import router as account_router
from app.routers.media import router as media_router
from app.routers.projects import router as projects_router
from app.schemas.act_image import (
    ActImageJobResponse,
    ActIllustrationRequest,
    ProjectActIllustrationsResponse,
)
from app.schemas.story_request import StoryRequest
from app.schemas.story_output import StoryOutput
from app.services.act_image_store import STORAGE_DIR, act_image_store
from app.services.db_repository import db_repo
from app.services.fal_service import fal_service
from app.services.gemini_service import gemini_service


@asynccontextmanager
async def lifespan(_app: FastAPI):
    print(
        f"[Airector] Active AI providers — "
        f"Text (Gemini): GEMINI_MODEL={gemini_service.model} | "
        f"Image/Video (fal.ai): FAL_KEY_SET={fal_service.is_configured()}, "
        f"Z_IMAGE={fal_service.z_image_url}, "
        f"VIDEO_I2V={fal_service.video_i2v_url}, "
        f"VIDEO_T2V={fal_service.video_t2v_url}"
    )
    recovered = db_repo.recover_stale_jobs_on_startup()
    if recovered:
        print(f"[Airector] Recovered {recovered} interrupted generation job(s) on startup.")
    yield


app = FastAPI(
    title="Airector API",
    description="AI Content Director Backend",
    version="1.1.0",
    lifespan=lifespan,
)

# Serve persisted generated illustrations and assembled media
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/storage", StaticFiles(directory=str(STORAGE_DIR)), name="storage")

# Allow React frontend to communicate with this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5175",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects_router)
app.include_router(account_router)
app.include_router(media_router)


@app.get("/")
async def root():
    return {
        "message": "Airector Backend is running!",
        "status": "success",
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
    }


@app.post(
    "/api/story/generate",
    response_model=StoryOutput,
)
async def generate_story(request: StoryRequest):
    try:
        story_input = request.model_dump()
        story = await gemini_service.generate_story(story_input)
        return story

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid generated story: {error}",
        )

    except Exception as error:
        print("\n========== STORY GENERATION ERROR ==========")
        print(f"Error Type: {type(error).__name__}")
        print(f"Error Message: {error}")
        traceback.print_exc()
        print("============================================\n")

        raise HTTPException(
            status_code=502,
            detail="Story generation failed. Check backend logs.",
        )


async def _execute_act_image_job(job_id: str, req_dict: dict) -> None:
    try:
        final_prompt, mood, composition_guide = await asyncio.to_thread(
            gemini_service.prepare_act_prompt,
            req_dict,
        )

        await act_image_store.mark_processing(
            job_id=job_id,
            prompt_used=final_prompt,
            mood=mood,
            visual_composition=composition_guide,
        )

        image_bytes, mime_type, model_used = await fal_service.generate_image(
            prompt=final_prompt,
            aspect_ratio=req_dict.get("aspect_ratio") or "16:9",
            project_id=req_dict.get("project_id"),
            job_id=job_id,
        )

        await act_image_store.mark_completed(
            job_id=job_id,
            image_bytes=image_bytes,
            mime_type=mime_type,
            model_name=model_used,
            prompt_used=final_prompt,
            mood=mood,
            visual_composition=composition_guide,
        )

        # Sync completed illustration into SQLite chapter record if this project exists in DB
        saved_job = act_image_store.get_job(job_id)
        if saved_job and saved_job.image_url:
            story = db_repo.get_story_with_chapters(req_dict["project_id"])
            if story:
                chapters = story.get("chapters") or []
                idx = int(req_dict["act_index"])
                if 0 <= idx < len(chapters):
                    db_repo.update_chapter_illustration(
                        chapter_id=chapters[idx]["chapter_id"],
                        image_asset_id=saved_job.asset_id,
                        image_url=saved_job.image_url,
                        mood=mood,
                        visual_composition=composition_guide,
                        prompt_used=final_prompt,
                    )

    except Exception as error:
        print("\n========== ACT ILLUSTRATION ERROR ==========")
        print(f"Job ID: {job_id}")
        print(f"Error Type: {type(error).__name__}")
        print(f"Error Message: {error}")
        traceback.print_exc()
        print("============================================\n")
        await act_image_store.mark_failed(
            job_id=job_id,
            error_message=str(error) or "Act illustration generation failed.",
        )


@app.post(
    "/api/acts/generate-image",
    response_model=ActImageJobResponse,
    status_code=202,
)
async def create_act_illustration_job(request: ActIllustrationRequest):
    req_dict = request.model_dump()
    retry_count = act_image_store.get_previous_retry_count(
        req_dict["project_id"],
        req_dict["act_index"],
    )
    job = await act_image_store.create_job(req_dict, retry_count=retry_count)
    asyncio.create_task(_execute_act_image_job(job.job_id, req_dict))
    return job


@app.get(
    "/api/acts/jobs/{job_id}",
    response_model=ActImageJobResponse,
)
async def get_act_illustration_job(job_id: str):
    job = act_image_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Illustration job not found.")
    return job


@app.get(
    "/api/acts/projects/{project_id}",
    response_model=ProjectActIllustrationsResponse,
)
async def get_project_act_illustrations(project_id: str):
    return act_image_store.get_project_acts(project_id)
