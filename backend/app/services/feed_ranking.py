"""Deterministic, configurable SQL ranking signals for the For You feed."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import uuid

from sqlalchemy import ColumnElement, case, func, literal, select

from app.models.interaction import Comment, PostLike
from app.models.post import Post, PostType, ProjectDetails, ProjectSkill
from app.models.skill import UserSkill


@dataclass(frozen=True)
class FeedRankingWeights:
    """Configurable integer weights for explainable feed ranking."""

    recency_6h: int = 50
    recency_24h: int = 30
    recency_7d: int = 10
    shared_skill: int = 20
    like: int = 3
    comment: int = 5
    project_type: int = 10
    media_type: int = 5
    text_type: int = 0


def build_for_you_score_expression(
    *,
    viewer_id: uuid.UUID,
    now: datetime,
    weights: FeedRankingWeights,
) -> ColumnElement[int]:
    """Build a deterministic SQL integer relevance score expression for Post."""
    recency_score = case(
        (Post.created_at >= now - timedelta(hours=6), literal(weights.recency_6h)),
        (Post.created_at >= now - timedelta(hours=24), literal(weights.recency_24h)),
        (Post.created_at >= now - timedelta(days=7), literal(weights.recency_7d)),
        else_=literal(0),
    )

    post_type_score = case(
        (Post.post_type == PostType.PROJECT, literal(weights.project_type)),
        (Post.post_type == PostType.MEDIA, literal(weights.media_type)),
        else_=literal(weights.text_type),
    )

    like_count_sq = (
        select(func.count(PostLike.id))
        .where(PostLike.post_id == Post.id)
        .correlate(Post)
        .scalar_subquery()
    )
    comment_count_sq = (
        select(func.count(Comment.id))
        .where(Comment.post_id == Post.id, Comment.deleted_at.is_(None))
        .correlate(Post)
        .scalar_subquery()
    )

    viewer_skill_ids = select(UserSkill.skill_id).where(UserSkill.user_id == viewer_id)
    shared_skills_sq = (
        select(func.count(ProjectSkill.id))
        .join(ProjectDetails, ProjectSkill.project_id == ProjectDetails.id)
        .where(
            ProjectDetails.post_id == Post.id,
            ProjectSkill.skill_id.in_(viewer_skill_ids),
        )
        .correlate(Post)
        .scalar_subquery()
    )

    return (
        recency_score
        + post_type_score
        + (like_count_sq * literal(weights.like))
        + (comment_count_sq * literal(weights.comment))
        + (shared_skills_sq * literal(weights.shared_skill))
    )
