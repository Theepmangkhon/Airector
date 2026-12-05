import traceback
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.schemas.story_request import StoryRequest
from app.schemas.story_output import StoryOutput
from app.services.gemini_service import gemini_service


app = FastAPI(
    title="Airector API",
    description="AI Content Director Backend",
    version="1.0.0"
)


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


@app.get("/")
async def root():
    return {
        "message": "Airector Backend is running!",
        "status": "success"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy"
    }


@app.post(
    "/api/story/generate",
    response_model=StoryOutput
)
async def generate_story(request: StoryRequest):

    try:
        story_input = request.model_dump()

        story = await gemini_service.generate_story(
            story_input
        )

        return story

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid generated story: {error}"
        )

    except Exception as error:
        print("\n========== STORY GENERATION ERROR ==========")
        print(f"Error Type: {type(error).__name__}")
        print(f"Error Message: {error}")
        traceback.print_exc()
        print("============================================\n")

        raise HTTPException(
            status_code=502,
            detail="Story generation failed. Check backend logs."
        )
