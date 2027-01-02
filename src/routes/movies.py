import datetime
import math
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from database import get_db, MovieModel
from database.models import (
    CountryModel,
    GenreModel,
    ActorModel,
    LanguageModel, MovieStatusEnum,
)
from schemas.movies import (
    MovieList,
    MovieCreate,
    MovieDetails,
    MovieUpdate,
)

router = APIRouter()

DBDep = Annotated[AsyncSession, Depends(get_db)]


async def get_or_create(session, model, lookup_field, value):
    result = await session.execute(
        select(model).where(getattr(model, lookup_field) == value)
    )
    search_obj = result.scalar_one_or_none()
    if search_obj is None:
        new_obj = model(**{f"{lookup_field}": value})
        session.add(new_obj)
        search_obj = new_obj
    return search_obj


@router.get("/movies/", response_model=MovieList)
async def get_movies(
    db: DBDep,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=10, ge=1, le=20)
):
    movies = await db.scalars(
        select(MovieModel)
        .order_by(desc(MovieModel.id))
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    movies = movies.all()

    if len(movies) == 0:
        raise HTTPException(
            status_code=404, detail="No movies found."
        )

    count_movies = await db.scalar(select(func.count()).select_from(MovieModel))

    prev_page = f"/theater/movies/?page={page - 1}&per_page={per_page}"
    if page == 1:
        prev_page = None

    next_page = f"/theater/movies/?page={page + 1}&per_page={per_page}"
    if page == math.ceil(count_movies / per_page):
        next_page = None

    result = {
        "movies": movies,
        "prev_page": prev_page,
        "next_page": next_page,
        "total_pages": math.ceil(count_movies / per_page),
        "total_items": count_movies,
    }

    return result


@router.post("/movies/", response_model=MovieDetails, status_code=201)
async def create_movie(db: DBDep, movie: MovieCreate):
    db_movie = await db.execute(
        select(MovieModel).where(
            MovieModel.name == movie.name,
            MovieModel.date == movie.date
        )
    )
    db_movie = db_movie.scalar_one_or_none()
    if db_movie is not None:
        raise HTTPException(
            status_code=409,
            detail=f"A movie with the name '{movie.name}' and release date '{movie.date}' already exists."
        )
    if (
        len(movie.name) > 255
        or (movie.score < 0 or movie.score > 100)
        or movie.budget < 0
        or movie.revenue < 0
        #or movie.status not in movie_status
        or movie.date > datetime.date.today() + datetime.timedelta(days=365)
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid input data."
        )
    r_status = MovieStatusEnum(movie.status)
    r_country = await get_or_create(db, CountryModel, "code", movie.country)
    r_genres = []
    for genre in movie.genres:
        db_genre = await get_or_create(db, GenreModel, "name", genre)
        r_genres.append(db_genre)
    r_actors = []
    for actor in movie.actors:
        db_actor = await get_or_create(db, ActorModel, "name", actor)
        r_actors.append(db_actor)
    r_languages = []
    for language in movie.languages:
        db_language = await get_or_create(db, LanguageModel, "name", language)
        r_languages.append(db_language)
    data = movie.model_dump(
        exclude={"status", "country", "genres", "actors", "languages"}
    )
    new_movie = MovieModel(
        **data,
        status=r_status,
        country=r_country,
        genres=r_genres,
        actors=r_actors,
        languages=r_languages
    )
    db.add(new_movie)
    await db.commit()

    stmt = (
        select(MovieModel)
        .options(
            joinedload(MovieModel.country),
            selectinload(MovieModel.genres),
            selectinload(MovieModel.actors),
            selectinload(MovieModel.languages),
        )
        .where(MovieModel.id == new_movie.id)
    )
    result = await db.execute(stmt)
    return result.unique().scalar_one()


@router.get("/movies/{movie_id}/", response_model=MovieDetails)
async def get_movie(db: DBDep, movie_id: int):
    stmt = (
        select(MovieModel)
        .options(
            joinedload(MovieModel.country),
            selectinload(MovieModel.genres),
            selectinload(MovieModel.actors),
            selectinload(MovieModel.languages),
        )
        .where(MovieModel.id == movie_id)
    )
    result = await db.execute(stmt)
    movie = result.unique().scalar_one_or_none()

    if not movie:
        raise HTTPException(
            status_code=404,
            detail="Movie with the given ID was not found."
        )

    return movie


@router.delete("/movies/{movie_id}/", status_code=204)
async def delete_movie(db: DBDep, movie_id: int):
    result = await db.execute(select(MovieModel).where(MovieModel.id == movie_id))
    movie = result.scalar_one_or_none()

    if not movie:
        raise HTTPException(
            status_code=404,
            detail="Movie with the given ID was not found."
        )

    await db.delete(movie)
    await db.commit()


@router.patch("/movies/{movie_id}/", status_code=200)
async def update_movie(db: DBDep, movie_id: int, movie_in: MovieUpdate):
    db_movie = await db.execute(
        select(MovieModel).where(MovieModel.id == movie_id)
    )
    db_movie = db_movie.scalar_one_or_none()
    if db_movie is None:
        raise HTTPException(
            status_code=404,
            detail="Movie with the given ID was not found."
        )
    if (
        (movie_in.name is not None and len(movie_in.name) > 255)
        or (movie_in.score is not None and (movie_in.score < 0 or movie_in.score > 100))
        or (movie_in.budget is not None and movie_in.budget < 0)
        or (movie_in.revenue is not None and movie_in.revenue < 0)
        #or (movie_in.status is not None and movie_in.status not in movie_status)
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid input data."
        )
    movie_data = movie_in.model_dump(exclude_unset=True)
    for field_name, new_value in movie_data.items():
        if new_value is not None:
            setattr(db_movie, field_name, new_value)
    await db.commit()
    await db.refresh(db_movie)
    return {"detail": "Movie updated successfully."}
