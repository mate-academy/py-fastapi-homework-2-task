import math
from typing import Any, Callable, Coroutine, Iterable, Type, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from database import get_db, MovieModel
from database.models import CountryModel, GenreModel, ActorModel, LanguageModel
from schemas import (
    MovieCreateSchema,
    MovieDetailSchema,
    MovieListItemSchema,
    MovieListResponseSchema,
    MovieUpdateSchema,
)

MOVIES_URL = "/theater/movies/"
MOVIE_NOT_FOUND = "Movie with the given ID was not found."
INVALID_INPUT = "Invalid input data."


class InvalidBodyAs400Route(APIRoute):
    """Return 400 "Invalid input data." when the request body fails validation.

    Query and path parameter errors keep the default 422 response.
    """

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original_handler = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                return await original_handler(request)
            except RequestValidationError as exc:
                if any(error["loc"] and error["loc"][0] == "body" for error in exc.errors()):
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content={"detail": INVALID_INPUT},
                    )
                raise

        return handler


router = APIRouter(route_class=InvalidBodyAs400Route)

ModelT = TypeVar("ModelT")


def build_page_link(page: int, per_page: int) -> str:
    return f"{MOVIES_URL}?page={page}&per_page={per_page}"


async def get_or_create(db: AsyncSession, model: Type[ModelT], **fields: Any) -> ModelT:
    instance = await db.scalar(select(model).filter_by(**fields))
    if instance is None:
        instance = model(**fields)
        db.add(instance)
        await db.flush()
    return instance


async def get_or_create_many(
    db: AsyncSession, model: Type[ModelT], names: Iterable[str]
) -> list[ModelT]:
    unique_names = dict.fromkeys(name.strip() for name in names if name.strip())
    return [await get_or_create(db, model, name=name) for name in unique_names]


async def get_movie_with_relations(db: AsyncSession, movie_id: int) -> MovieModel | None:
    return await db.scalar(
        select(MovieModel)
        .where(MovieModel.id == movie_id)
        .options(
            joinedload(MovieModel.country),
            selectinload(MovieModel.genres),
            selectinload(MovieModel.actors),
            selectinload(MovieModel.languages),
        )
    )


async def get_movie_or_404(db: AsyncSession, movie_id: int) -> MovieModel:
    movie = await db.get(MovieModel, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MOVIE_NOT_FOUND)
    return movie


@router.get("/movies/", response_model=MovieListResponseSchema)
async def get_movies(
    page: int = Query(1, ge=1),
    per_page: int = Query(10, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
) -> MovieListResponseSchema:
    total_items = await db.scalar(select(func.count()).select_from(MovieModel))
    total_pages = math.ceil(total_items / per_page) if total_items else 0

    if page > total_pages:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No movies found.")

    result = await db.scalars(
        select(MovieModel)
        .order_by(*MovieModel.default_order_by())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )

    return MovieListResponseSchema(
        movies=[MovieListItemSchema.model_validate(movie) for movie in result.all()],
        prev_page=build_page_link(page - 1, per_page) if page > 1 else None,
        next_page=build_page_link(page + 1, per_page) if page < total_pages else None,
        total_pages=total_pages,
        total_items=total_items,
    )


@router.post(
    "/movies/",
    response_model=MovieDetailSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_movie(
    movie_data: MovieCreateSchema,
    db: AsyncSession = Depends(get_db),
) -> MovieModel:
    duplicate = await db.scalar(
        select(MovieModel.id).where(
            MovieModel.name == movie_data.name,
            MovieModel.date == movie_data.date,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"A movie with the name '{movie_data.name}' and release date "
                f"'{movie_data.date}' already exists."
            ),
        )

    try:
        movie = MovieModel(
            name=movie_data.name,
            date=movie_data.date,
            score=movie_data.score,
            overview=movie_data.overview,
            status=movie_data.status,
            budget=movie_data.budget,
            revenue=movie_data.revenue,
            country=await get_or_create(db, CountryModel, code=movie_data.country),
            genres=await get_or_create_many(db, GenreModel, movie_data.genres),
            actors=await get_or_create_many(db, ActorModel, movie_data.actors),
            languages=await get_or_create_many(db, LanguageModel, movie_data.languages),
        )
        db.add(movie)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_INPUT)

    return await get_movie_with_relations(db, movie.id)


@router.get("/movies/{movie_id}/", response_model=MovieDetailSchema)
async def get_movie(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
) -> MovieModel:
    movie = await get_movie_with_relations(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=MOVIE_NOT_FOUND)
    return movie


@router.delete("/movies/{movie_id}/", status_code=status.HTTP_204_NO_CONTENT)
async def delete_movie(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    movie = await get_movie_or_404(db, movie_id)
    await db.delete(movie)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/movies/{movie_id}/")
async def update_movie(
    movie_id: int,
    movie_data: MovieUpdateSchema,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    movie = await get_movie_or_404(db, movie_id)

    for field, value in movie_data.model_dump(exclude_unset=True).items():
        setattr(movie, field, value)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_INPUT)

    return {"detail": "Movie updated successfully."}
