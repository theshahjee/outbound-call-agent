from fastapi import APIRouter
router = APIRouter(
    prefix="/health",
    tags=["health"],
)
#auth = VerifyToken()


@router.get("")
async def health_check():
    """
    Basic health check endpoint that returns the API status.
    """
    return {
        "status": "healthy",
        "message": "API is running"
    }
