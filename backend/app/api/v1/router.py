"""Central API v1 router.

All v1 business module routers must be registered here.
"""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.feed import router as feed_router
from app.api.v1.interactions import comments_router, post_interactions_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.posts import router as posts_router
from app.api.v1.posts import users_posts_router
from app.api.v1.profiles import router as profiles_router
from app.api.v1.search import explore_router, search_router
from app.api.v1.social import follow_requests_router, users_social_router

api_v1_router = APIRouter()
api_v1_router.include_router(auth_router)
api_v1_router.include_router(profiles_router)
api_v1_router.include_router(posts_router)
api_v1_router.include_router(feed_router)
api_v1_router.include_router(post_interactions_router)
api_v1_router.include_router(comments_router)
api_v1_router.include_router(users_posts_router)
api_v1_router.include_router(users_social_router)
api_v1_router.include_router(follow_requests_router)
api_v1_router.include_router(search_router)
api_v1_router.include_router(explore_router)
api_v1_router.include_router(notifications_router)
