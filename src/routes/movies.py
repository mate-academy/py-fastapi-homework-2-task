import math
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database.models import (
    ActorModel,
    CountryModel,
    GenreModel,
    LanguageModel,
    MovieModel,
)
from database import get_db
from schemas.movies import (
    DetailMessageSchema,
    MovieCreateRequestSchema,
    MovieDetailResponseSchema,
    MovieListResponseSchema,
    MovieUpdateRequestSchema,
)

router = APIRouter(prefix="/movies", tags=["movies"])

BASE_PATH = "/theater/movies/"
NamedModelT = TypeVar(
    "NamedModelT", GenreModel, ActorModel, LanguageModel
)


async def _get_or_create_named(
    db: AsyncSession,
    model: type[NamedModelT],
    names: list[str],
) -> list[NamedModelT]:
    unique_names = list(
        dict.fromkeys(name.strip() for name in names if name.strip())
    )
    if not unique_names:
        return []

    result = await db.execute(
        select(model).where(model.name.in_(unique_names))
    )
    existing = {obj.name: obj for obj in result.scalars().all()}

    entities: list[NamedModelT] = []
    for name in unique_names:
        entity = existing.get(name)
        if entity is None:
            entity = model(name=name)
            db.add(entity)
            existing[name] = entity
        entities.append(entity)
    return entities


async def _get_or_create_country(
    db: AsyncSession,
    code: str,
) -> CountryModel:
    normalized_code = code.strip().upper()
    result = await db.execute(
        select(CountryModel).where(CountryModel.code == normalized_code)
    )
    country = result.scalar_one_or_none()
    if country is None:
        country = CountryModel(code=normalized_code, name=None)
        db.add(country)
        await db.flush()
    return country


@router.get("/", response_model=MovieListResponseSchema)
async def get_movies(
    page: int = Query(1, ge=1),
    per_page: int = Query(10, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
) -> MovieListResponseSchema:
    total_items = (
        await db.execute(select(func.count(MovieModel.id)))
    ).scalar_one()

    total_pages = math.ceil(total_items / per_page) if total_items else 0
    if page > total_pages:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No movies found.",
        )

    offset = (page - 1) * per_page
    result = await db.execute(
        select(MovieModel)
        .order_by(MovieModel.id.desc())
        .offset(offset)
        .limit(per_page)
    )
    movies = result.scalars().all()

    prev_page = (
        f"{BASE_PATH}?page={page - 1}&per_page={per_page}"
        if page > 1
        else None
    )
    next_page = (
        f"{BASE_PATH}?page={page + 1}&per_page={per_page}"
        if page < total_pages
        else None
    )

    return MovieListResponseSchema(
        movies=movies,
        prev_page=prev_page,
        next_page=next_page,
        total_pages=total_pages,
        total_items=total_items,
    )


@router.post(
    "/",
    response_model=MovieDetailResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_movie(
    payload: MovieCreateRequestSchema,
    db: AsyncSession = Depends(get_db),
) -> MovieDetailResponseSchema:
    duplicate = (
        await db.execute(
            select(MovieModel).where(
                MovieModel.name == payload.name,
                MovieModel.date == payload.date,
            )
        )
    ).scalar_one_or_none()

    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"A movie with the name '{payload.name}' "
                f"and release date '{payload.date}' already exists."
            ),
        )

    country = await _get_or_create_country(db, payload.country)
    genres = await _get_or_create_named(db, GenreModel, payload.genres)
    actors = await _get_or_create_named(db, ActorModel, payload.actors)
    languages = await _get_or_create_named(
        db, LanguageModel, payload.languages
    )

    movie = MovieModel(
        name=payload.name,
        date=payload.date,
        score=payload.score,
        overview=payload.overview,
        status=payload.status,
        budget=payload.budget,
        revenue=payload.revenue,
        country=country,
        genres=genres,
        actors=actors,
        languages=languages,
    )
    db.add(movie)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"A movie with the name '{payload.name}' "
                f"and release date '{payload.date}' already exists."
            ),
        )

    created = (
        await db.execute(
            select(MovieModel)
            .options(
                selectinload(MovieModel.country),
                selectinload(MovieModel.genres),
                selectinload(MovieModel.actors),
                selectinload(MovieModel.languages),
            )
            .where(MovieModel.id == movie.id)
        )
    ).scalar_one()

    return MovieDetailResponseSchema.model_validate(created)


@router.get("/{movie_id}/", response_model=MovieDetailResponseSchema)
async def get_movie_by_id(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
) -> MovieDetailResponseSchema:
    movie = (
        await db.execute(
            select(MovieModel)
            .options(
                selectinload(MovieModel.country),
                selectinload(MovieModel.genres),
                selectinload(MovieModel.actors),
                selectinload(MovieModel.languages),
            )
            .where(MovieModel.id == movie_id)
        )
    ).scalar_one_or_none()

    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )

    return MovieDetailResponseSchema.model_validate(movie)


@router.patch("/{movie_id}/", response_model=DetailMessageSchema)
async def update_movie(
    movie_id: int,
    payload: MovieUpdateRequestSchema,
    db: AsyncSession = Depends(get_db),
) -> DetailMessageSchema:
    movie = (
        await db.execute(select(MovieModel).where(MovieModel.id == movie_id))
    ).scalar_one_or_none()

    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    next_name = update_data.get("name", movie.name)
    next_date = update_data.get("date", movie.date)

    if "name" in update_data or "date" in update_data:
        duplicate = (
            await db.execute(
                select(MovieModel).where(
                    MovieModel.name == next_name,
                    MovieModel.date == next_date,
                    MovieModel.id != movie_id,
                )
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"A movie with the name '{next_name}' "
                    f"and release date '{next_date}' already exists."
                ),
            )

    for field, value in update_data.items():
        setattr(movie, field, value)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"A movie with the name '{next_name}' "
                f"and release date '{next_date}' already exists."
            ),
        )

    return DetailMessageSchema(detail="Movie updated successfully.")


@router.delete("/{movie_id}/", status_code=status.HTTP_204_NO_CONTENT)
async def delete_movie(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    movie = (
        await db.execute(select(MovieModel).where(MovieModel.id == movie_id))
    ).scalar_one_or_none()

    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )

    await db.delete(movie)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
