from fastapi import APIRouter

from app.api.v1 import auth, parser, tasks, test_attempts, test_variants

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(tasks.router, prefix="/tasks", tags=["tasks"])
api_router.include_router(test_variants.router, prefix="/test-variants", tags=["test-variants"])
api_router.include_router(test_attempts.router, prefix="/test-attempts", tags=["test-attempts"])
api_router.include_router(parser.router, prefix="/parser", tags=["parser"])
