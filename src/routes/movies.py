import math

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from database import get_db, MovieModel
from database.models import CountryModel, GenreModel, ActorModel, LanguageModel
from schemas import MovieListResponseSchema, MovieDetailSchema, MovieCreateSchema, MovieUpdateSchema

router = APIRouter()


def create_pagination_url(
        page: int,
        per_page: int
) -> str:
    return f"/theater/movies/?page={page}&per_page={per_page}"


async def get_movie_with_relations(
        db: AsyncSession,
        movie_id: int,
) -> MovieModel | None:
    query = (
        select(MovieModel)
        .where(MovieModel.id == movie_id)
        .options(
            joinedload(MovieModel.country),
            joinedload(MovieModel.genres),
            joinedload(MovieModel.actors),
            joinedload(MovieModel.languages),
        )
    )
    result = await db.scalars(query)
    db_movie = result.unique().one_or_none()
    return db_movie


@router.get("/movies/{movie_id}/", response_model=MovieDetailSchema)
async def read_movie(
        movie_id: int,
        db: AsyncSession = Depends(get_db)
) -> MovieModel:
    db_movie = await get_movie_with_relations(db, movie_id)

    if db_movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found."
        )
    return db_movie


@router.get("/movies/", response_model=MovieListResponseSchema)
async def read_movies(
        db: AsyncSession = Depends(get_db),
        per_page: int = Query(10, ge=1, le=20),
        page: int = Query(1, ge=1)
) -> dict:
    db_count = select(func.count()).select_from(MovieModel)
    total_items = await db.scalar(db_count)
    skip = (page - 1) * per_page
    query = select(MovieModel).order_by(MovieModel.id.desc()).offset(skip).limit(per_page)
    result = await db.scalars(query)
    db_movies = result.all()

    if not db_movies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No movies found."
        )

    total_pages = math.ceil(total_items / per_page)

    has_prev_page = page > 1
    has_next_page = page < total_pages

    return {
        "movies": db_movies,
        "prev_page": create_pagination_url(page=page - 1, per_page=per_page) if has_prev_page else None,
        "next_page": create_pagination_url(page=page + 1, per_page=per_page) if has_next_page else None,
        "total_pages": total_pages,
        "total_items": total_items
    }


async def get_or_create(
        db: AsyncSession,
        model: type,
        **kwargs: str
) -> object:
    db_entity_query = select(model).filter_by(**kwargs)
    db_entity = await db.scalars(db_entity_query)
    db_entity_result = db_entity.first()

    if db_entity_result is None:
        new_entity = model(**kwargs)
        db.add(new_entity)
        await db.flush()
        return new_entity
    return db_entity_result


@router.post("/movies/", response_model=MovieDetailSchema, status_code=status.HTTP_201_CREATED)
async def create_movie(
        movie: MovieCreateSchema,
        db: AsyncSession = Depends(get_db),
) -> MovieModel:
    # Check if movie with the same name and release date is exist in DB.
    existing_query = (
        select(MovieModel)
        .where(MovieModel.name == movie.name)
        .where(MovieModel.date == movie.date)
    )
    existing_movie = await db.scalars(existing_query)
    existing_movie_result = existing_movie.first()

    if existing_movie_result is not None:
        raise HTTPException(
            detail=f"A movie with the name '{movie.name}' and release date '{movie.date}' already exists.",
            status_code=status.HTTP_409_CONFLICT
        )

    # If movie does not exist than create movie
    movie_data = movie.model_dump(
        exclude={"country", "genres", "actors", "languages"}
    )
    country = await get_or_create(db, CountryModel, code=movie.country)
    genres = [await get_or_create(db, GenreModel, name=genre) for genre in movie.genres]
    actors = [await get_or_create(db, ActorModel, name=actor) for actor in movie.actors]
    languages = [await get_or_create(db, LanguageModel, name=language) for language in movie.languages]

    db_movie = MovieModel(
        **movie_data,
        country=country,
        genres=genres,
        actors=actors,
        languages=languages,
    )
    db.add(db_movie)
    await db.commit()
    return await get_movie_with_relations(db, db_movie.id)


@router.patch("/movies/{movie_id}/")
async def update_movie(
        movie_id: int,
        movie: MovieUpdateSchema,
        db: AsyncSession = Depends(get_db)
) -> dict:
    existing_movie = await db.get(MovieModel, movie_id)
    if existing_movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found."
        )

    movie_data = movie.model_dump(exclude_unset=True)

    for field, value in movie_data.items():
        setattr(existing_movie, field, value)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            detail="Invalid input data.",
            status_code=status.HTTP_400_BAD_REQUEST
        ) from None

    return {
        "detail": "Movie updated successfully."
    }


@router.delete("/movies/{movie_id}/", status_code=status.HTTP_204_NO_CONTENT)
async def delete_movie(
        movie_id: int,
        db: AsyncSession = Depends(get_db)
) -> None:
    db_movie = await db.get(MovieModel, movie_id)
    if db_movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found."
        )
    await db.delete(db_movie)
    await db.commit()
