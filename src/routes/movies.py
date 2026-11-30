from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from database import get_db, MovieModel
from database.models import (
    ActorModel,
    CountryModel,
    GenreModel,
    LanguageModel,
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
INVALID_INPUT = "Invalid input data."


def build_page_link(page: int, per_page: int) -> str:
    return f"/theater/movies/?page={page}&per_page={per_page}"


async def get_movie_with_relations(
    db: AsyncSession, movie_id: int
) -> MovieModel | None:
    result = await db.execute(
        select(MovieModel)
        .options(
            joinedload(MovieModel.country),
            joinedload(MovieModel.genres),
            joinedload(MovieModel.actors),
            joinedload(MovieModel.languages),
        )
        .where(MovieModel.id == movie_id)
    )
    return result.unique().scalar_one_or_none()


async def get_or_create(db: AsyncSession, model, **fields):
    """Return an existing row matching the fields, or create a new one."""
    instance = await db.scalar(select(model).filter_by(**fields))
    if instance is None:
        instance = model(**fields)
        db.add(instance)
        await db.flush()
    return instance


@router.get("/movies/", response_model=MovieListResponseSchema)
async def get_movies(
    page: int = Query(1, ge=1),
    per_page: int = Query(10, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
) -> MovieListResponseSchema:
    total_items = await db.scalar(
        select(func.count()).select_from(MovieModel)
    )
    if not total_items:
        raise HTTPException(status_code=404, detail="No movies found.")

    total_pages = (total_items + per_page - 1) // per_page
    if page > total_pages:
        raise HTTPException(status_code=404, detail="No movies found.")

    result = await db.execute(
        select(MovieModel)
        .order_by(MovieModel.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    movies = result.scalars().all()

    return MovieListResponseSchema(
        movies=[
            MovieListItemSchema.model_validate(movie) for movie in movies
        ],
        prev_page=build_page_link(page - 1, per_page) if page > 1 else None,
        next_page=(
            build_page_link(page + 1, per_page)
            if page < total_pages
            else None
        ),
        total_pages=total_pages,
        total_items=total_items,
    )


@router.post(
    "/movies/",
    response_model=MovieDetailSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_movie(
    movie_data: MovieCreateSchema, db: AsyncSession = Depends(get_db)
) -> MovieModel:
    duplicate = await db.scalar(
        select(MovieModel).where(
            MovieModel.name == movie_data.name,
            MovieModel.date == movie_data.date,
        )
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail=(
                f"A movie with the name '{movie_data.name}' and release "
                f"date '{movie_data.date}' already exists."
            ),
        )

    try:
        country = await get_or_create(
            db, CountryModel, code=movie_data.country
        )
        genres = [
            await get_or_create(db, GenreModel, name=name)
            for name in movie_data.genres
        ]
        actors = [
            await get_or_create(db, ActorModel, name=name)
            for name in movie_data.actors
        ]
        languages = [
            await get_or_create(db, LanguageModel, name=name)
            for name in movie_data.languages
        ]

        movie = MovieModel(
            name=movie_data.name,
            date=movie_data.date,
            score=movie_data.score,
            overview=movie_data.overview,
            status=movie_data.status,
            budget=movie_data.budget,
            revenue=movie_data.revenue,
            country=country,
            genres=genres,
            actors=actors,
            languages=languages,
        )
        db.add(movie)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=400, detail=INVALID_INPUT)

    return await get_movie_with_relations(db, movie.id)


@router.get("/movies/{movie_id}/", response_model=MovieDetailSchema)
async def get_movie(
    movie_id: int, db: AsyncSession = Depends(get_db)
) -> MovieModel:
    movie = await get_movie_with_relations(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail=MOVIE_NOT_FOUND)
    return movie


@router.delete(
    "/movies/{movie_id}/", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_movie(
    movie_id: int, db: AsyncSession = Depends(get_db)
) -> None:
    movie = await db.get(MovieModel, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail=MOVIE_NOT_FOUND)
    await db.delete(movie)
    await db.commit()


@router.patch("/movies/{movie_id}/")
async def update_movie(
    movie_id: int,
    movie_data: MovieUpdateSchema,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    movie = await db.get(MovieModel, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail=MOVIE_NOT_FOUND)

    for field, value in movie_data.model_dump(exclude_unset=True).items():
        setattr(movie, field, value)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=400, detail=INVALID_INPUT)

    return {"detail": "Movie updated successfully."}
