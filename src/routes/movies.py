from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from pydantic import ValidationError
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from database import get_db, MovieModel
from database.models import (
    ActorModel,
    CountryModel,
    GenreModel,
    LanguageModel,
    MovieStatusEnum,
)
from schemas.movies import (
    MovieCreateSchema,
    MovieDetailSchema,
    MovieListItemSchema,
    MovieListResponseSchema,
    MovieUpdateSchema,
)


router = APIRouter()

MOVIE_NOT_FOUND = "Movie with the given ID was not found."


async def _get_movie_details(db: AsyncSession, movie_id: int) -> MovieModel | None:
    result = await db.execute(
        select(MovieModel)
        .where(MovieModel.id == movie_id)
        .options(
            joinedload(MovieModel.country),
            joinedload(MovieModel.genres),
            joinedload(MovieModel.actors),
            joinedload(MovieModel.languages),
        )
    )
    return result.unique().scalars().first()


async def _get_or_create_entities(
        db: AsyncSession,
        model: type[GenreModel] | type[ActorModel] | type[LanguageModel],
        names: list[str],
) -> list[GenreModel] | list[ActorModel] | list[LanguageModel]:
    unique_names = list(dict.fromkeys(names))
    if not unique_names:
        return []

    result = await db.execute(select(model).where(model.name.in_(unique_names)))
    entities_by_name = {entity.name: entity for entity in result.scalars().all()}

    for name in unique_names:
        if name not in entities_by_name:
            entity = model(name=name)
            db.add(entity)
            entities_by_name[name] = entity

    return [entities_by_name[name] for name in unique_names]


@router.get("/movies/", response_model=MovieListResponseSchema)
async def get_movies(
        page: int = Query(default=1, ge=1),
        per_page: int = Query(default=10, ge=1, le=20),
        db: AsyncSession = Depends(get_db),
):
    total_items = await db.scalar(select(func.count(MovieModel.id))) or 0
    result = await db.execute(
        select(MovieModel)
        .order_by(MovieModel.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    movies = result.scalars().all()
    if not movies:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No movies found.")

    total_pages = (total_items + per_page - 1) // per_page
    return {
        "movies": [MovieListItemSchema.model_validate(movie) for movie in movies],
        "prev_page": f"/theater/movies/?page={page - 1}&per_page={per_page}" if page > 1 else None,
        "next_page": (
            f"/theater/movies/?page={page + 1}&per_page={per_page}"
            if page < total_pages else None
        ),
        "total_pages": total_pages,
        "total_items": total_items,
    }


@router.post(
    "/movies/",
    response_model=MovieDetailSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_movie(
        payload: Any = Body(default=None),
        db: AsyncSession = Depends(get_db),
):
    try:
        movie_data = MovieCreateSchema.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid input data.",
        ) from exc

    existing_movie = await db.scalar(
        select(MovieModel).where(
            MovieModel.name == movie_data.name,
            MovieModel.date == movie_data.date,
        )
    )
    if existing_movie is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"A movie with the name '{movie_data.name}' and release date "
                f"'{movie_data.date.isoformat()}' already exists."
            ),
        )

    country = await db.scalar(
        select(CountryModel).where(CountryModel.code == movie_data.country)
    )
    if country is None:
        country = CountryModel(code=movie_data.country)
        db.add(country)

    genres = await _get_or_create_entities(db, GenreModel, movie_data.genres)
    actors = await _get_or_create_entities(db, ActorModel, movie_data.actors)
    languages = await _get_or_create_entities(db, LanguageModel, movie_data.languages)

    movie = MovieModel(
        name=movie_data.name,
        date=movie_data.date,
        score=movie_data.score,
        overview=movie_data.overview,
        status=MovieStatusEnum(movie_data.status.value),
        budget=movie_data.budget,
        revenue=movie_data.revenue,
        country=country,
        genres=genres,
        actors=actors,
        languages=languages,
    )
    db.add(movie)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        duplicate = await db.scalar(
            select(MovieModel).where(
                MovieModel.name == movie_data.name,
                MovieModel.date == movie_data.date,
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"A movie with the name '{movie_data.name}' and release date "
                    f"'{movie_data.date.isoformat()}' already exists."
                ),
            ) from exc
        raise

    created_movie = await _get_movie_details(db, movie.id)
    return created_movie


@router.get("/movies/{movie_id}/", response_model=MovieDetailSchema)
async def get_movie(movie_id: int, db: AsyncSession = Depends(get_db)):
    movie = await _get_movie_details(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MOVIE_NOT_FOUND)
    return movie


@router.delete("/movies/{movie_id}/", status_code=status.HTTP_204_NO_CONTENT)
async def delete_movie(movie_id: int, db: AsyncSession = Depends(get_db)) -> Response:
    movie = await db.get(MovieModel, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MOVIE_NOT_FOUND)

    await db.delete(movie)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/movies/{movie_id}/")
async def update_movie(
        movie_id: int,
        payload: Any = Body(default=None),
        db: AsyncSession = Depends(get_db),
):
    movie = await db.get(MovieModel, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MOVIE_NOT_FOUND)

    try:
        movie_data = MovieUpdateSchema.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid input data.",
        ) from exc

    update_fields = movie_data.model_dump(exclude_unset=True)
    if any(value is None for value in update_fields.values()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid input data.",
        )

    for field, value in update_fields.items():
        if field == "status":
            value = MovieStatusEnum(value.value)
        setattr(movie, field, value)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid input data.",
        ) from exc

    return {"detail": "Movie updated successfully."}
