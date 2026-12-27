from typing import Annotated

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from database import get_db, MovieModel
from database.models import CountryModel, GenreModel, ActorModel, LanguageModel
from schemas.movies import (
    MovieCreateSchema,
    MovieDetailSchema,
    MovieListResponseSchema,
    MovieUpdateSchema,
)


class MovieRoute(APIRoute):
    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def route_handler(request: Request):
            try:
                return await original_handler(request)
            except RequestValidationError as exc:
                if request.method in {"POST", "PATCH"}:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid input data.",
                    ) from exc
                raise

        return route_handler


router = APIRouter(route_class=MovieRoute)

DBSession = Annotated[AsyncSession, Depends(get_db)]


@router.get("/movies/", response_model=MovieListResponseSchema)
async def get_movies_list(
    db: DBSession,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=10, ge=1, le=20),
):
    offset = (page - 1) * per_page

    query = (
        select(MovieModel)
        .order_by(MovieModel.id.desc())
        .offset(offset)
        .limit(per_page)
    )

    result = await db.scalars(query)
    movies = result.all()

    if not movies:
        raise HTTPException(
            status_code=404,
            detail="No movies found.",
        )

    total_items = await db.scalar(select(func.count()).select_from(MovieModel))

    total_pages = (total_items + per_page - 1) // per_page

    prev_page = None
    if page > 1:
        prev_page = f"/theater/movies/?page={page - 1}&per_page={per_page}"

    next_page = None
    if page < total_pages:
        next_page = f"/theater/movies/?page={page + 1}&per_page={per_page}"

    return {
        "movies": movies,
        "prev_page": prev_page,
        "next_page": next_page,
        "total_pages": total_pages,
        "total_items": total_items,
    }


@router.get(
    "/movies/{movie_id}/",
    response_model=MovieDetailSchema,
)
async def get_movie_detail(movie_id: int, db: DBSession):
    query = (
        select(MovieModel)
        .options(
            joinedload(MovieModel.country),
            joinedload(MovieModel.genres),
            joinedload(MovieModel.actors),
            joinedload(MovieModel.languages),
        )
        .where(MovieModel.id == movie_id)
    )

    result = await db.execute(query)
    movie = result.unique().scalar_one_or_none()

    if movie is None:
        raise HTTPException(
            status_code=404,
            detail="Movie with the given ID was not found.",
        )

    return movie


@router.post(
    "/movies/",
    response_model=MovieDetailSchema,
    status_code=201,
)
async def create_movie(
    payload: MovieCreateSchema,
    db: DBSession,
):
    duplicate_query = select(MovieModel).where(
        MovieModel.name == payload.name,
        MovieModel.date == payload.date,
    )
    existing_movie = await db.scalar(duplicate_query)

    if existing_movie is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"A movie with the name '{payload.name}' "
                f"and release date '{payload.date}' already exists."
            ),
        )

    country = await db.scalar(
        select(CountryModel).where(CountryModel.code == payload.country)
    )

    if country is None:
        country = CountryModel(code=payload.country)
        db.add(country)

    genres_result = await db.scalars(
        select(GenreModel).where(GenreModel.name.in_(payload.genres))
    )
    genres = list(genres_result.all())
    genre_names = {genre.name for genre in genres}

    for name in payload.genres:
        if name not in genre_names:
            genre = GenreModel(name=name)
            db.add(genre)
            genres.append(genre)
            genre_names.add(name)

    actors_result = await db.scalars(
        select(ActorModel).where(ActorModel.name.in_(payload.actors))
    )
    actors = list(actors_result.all())
    actor_names = {actor.name for actor in actors}

    for name in payload.actors:
        if name not in actor_names:
            actor = ActorModel(name=name)
            db.add(actor)
            actors.append(actor)
            actor_names.add(name)

    languages_result = await db.scalars(
        select(LanguageModel).where(LanguageModel.name.in_(payload.languages))
    )
    languages = list(languages_result.all())
    language_names = {language.name for language in languages}

    for name in payload.languages:
        if name not in language_names:
            language = LanguageModel(name=name)
            db.add(language)
            languages.append(language)
            language_names.add(name)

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
    await db.commit()

    query = (
        select(MovieModel)
        .options(
            joinedload(MovieModel.country),
            joinedload(MovieModel.genres),
            joinedload(MovieModel.actors),
            joinedload(MovieModel.languages),
        )
        .where(MovieModel.id == movie.id)
    )

    result = await db.execute(query)
    return result.unique().scalar_one()


@router.patch("/movies/{movie_id}/")
async def update_movie(
    movie_id: int,
    payload: MovieUpdateSchema,
    db: DBSession,
):
    movie = await db.get(MovieModel, movie_id)

    if movie is None:
        raise HTTPException(
            status_code=404,
            detail="Movie with the given ID was not found.",
        )

    update_data = payload.model_dump(exclude_unset=True)

    if any(value is None for value in update_data.values()):
        raise HTTPException(status_code=400, detail="Invalid input data.")

    for field, value in update_data.items():
        setattr(movie, field, value)

    await db.commit()

    return {"detail": "Movie updated successfully."}


@router.delete("/movies/{movie_id}/", status_code=204)
async def delete_movie(
    movie_id: int,
    db: DBSession,
):
    movie = await db.scalar(
        select(MovieModel).where(MovieModel.id == movie_id)
    )

    if movie is None:
        raise HTTPException(
            status_code=404,
            detail="Movie with the given ID was not found.",
        )

    await db.delete(movie)
    await db.commit()
