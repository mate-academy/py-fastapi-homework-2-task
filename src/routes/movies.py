from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database import MovieModel, get_db
from database.models import (
    ActorModel,
    CountryModel,
    GenreModel,
    LanguageModel,
)
from schemas.movies import (
    MessageSchema,
    MovieCreateSchema,
    MovieDetailSchema,
    MovieListResponseSchema,
    MovieUpdateSchema,
)


class MovieValidationRoute(APIRoute):
    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def route_handler(request: Request):
            try:
                return await original_handler(request)
            except RequestValidationError as exc:
                has_body_error = any(
                    error["loc"] and error["loc"][0] == "body"
                    for error in exc.errors()
                )

                if request.method in {"POST", "PATCH"} and has_body_error:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid input data.",
                    ) from exc

                raise

        return route_handler


router = APIRouter(route_class=MovieValidationRoute)

NOT_FOUND = "Movie with the given ID was not found."


async def get_movie_or_404(
        db: AsyncSession,
        movie_id: int,
) -> MovieModel:
    statement = (
        select(MovieModel)
        .where(MovieModel.id == movie_id)
        .options(
            selectinload(MovieModel.country),
            selectinload(MovieModel.genres),
            selectinload(MovieModel.actors),
            selectinload(MovieModel.languages),
        )
        .execution_options(populate_existing=True)
    )

    movie = await db.scalar(statement)

    if movie is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)

    return movie


async def get_or_create(
        db: AsyncSession,
        model,
        field_name: str,
        value: str,
):
    statement = select(model).where(
        getattr(model, field_name) == value
    )
    instance = await db.scalar(statement)

    if instance is None:
        instance = model(**{field_name: value})
        db.add(instance)
        await db.flush()

    return instance


async def get_related_entities(
        db: AsyncSession,
        model,
        names: list[str],
):
    entities = []

    for name in dict.fromkeys(names):
        entity = await get_or_create(db, model, "name", name)
        entities.append(entity)

    return entities


def duplicate_message(name, release_date) -> str:
    return (
        f"A movie with the name '{name}' "
        f"and release date '{release_date}' already exists."
    )


@router.get("/movies/", response_model=MovieListResponseSchema)
async def get_movies(
        page: int = Query(default=1, ge=1),
        per_page: int = Query(default=10, ge=1, le=20),
        db: AsyncSession = Depends(get_db),
):
    total_items = await db.scalar(
        select(func.count(MovieModel.id))
    )

    statement = (
        select(MovieModel)
        .order_by(MovieModel.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    result = await db.execute(statement)
    movies = result.scalars().all()

    if not movies:
        raise HTTPException(
            status_code=404,
            detail="No movies found.",
        )

    total_pages = (total_items + per_page - 1) // per_page
    base_url = "/theater/movies/"

    return {
        "movies": movies,
        "prev_page": (
            f"{base_url}?page={page - 1}&per_page={per_page}"
            if page > 1
            else None
        ),
        "next_page": (
            f"{base_url}?page={page + 1}&per_page={per_page}"
            if page < total_pages
            else None
        ),
        "total_pages": total_pages,
        "total_items": total_items,
    }


@router.post(
    "/movies/",
    response_model=MovieDetailSchema,
    status_code=201,
)
async def create_movie(
        movie_data: MovieCreateSchema,
        db: AsyncSession = Depends(get_db),
):
    duplicate_statement = select(MovieModel.id).where(
        MovieModel.name == movie_data.name,
        MovieModel.date == movie_data.date,
    )

    existing_id = await db.scalar(duplicate_statement)

    if existing_id is not None:
        raise HTTPException(
            status_code=409,
            detail=duplicate_message(movie_data.name, movie_data.date),
        )

    try:
        country = await get_or_create(
            db, CountryModel, "code", movie_data.country
        )
        genres = await get_related_entities(
            db, GenreModel, movie_data.genres
        )
        actors = await get_related_entities(
            db, ActorModel, movie_data.actors
        )
        languages = await get_related_entities(
            db, LanguageModel, movie_data.languages
        )

        fields = movie_data.model_dump(
            exclude={"country", "genres", "actors", "languages"}
        )

        movie = MovieModel(
            **fields,
            country=country,
            genres=genres,
            actors=actors,
            languages=languages,
        )
        db.add(movie)

        await db.flush()
        movie_id = movie.id
        await db.commit()

    except IntegrityError as exc:
        await db.rollback()

        existing_id = await db.scalar(duplicate_statement)

        if existing_id is not None:
            raise HTTPException(
                status_code=409,
                detail=duplicate_message(
                    movie_data.name,
                    movie_data.date,
                ),
            ) from exc

        raise HTTPException(
            status_code=400,
            detail="Invalid input data.",
        ) from exc

    return await get_movie_or_404(db, movie_id)


@router.get(
    "/movies/{movie_id}/",
    response_model=MovieDetailSchema,
)
async def get_movie(
        movie_id: int,
        db: AsyncSession = Depends(get_db),
):
    return await get_movie_or_404(db, movie_id)


@router.delete("/movies/{movie_id}/", status_code=204)
async def delete_movie(
        movie_id: int,
        db: AsyncSession = Depends(get_db),
):
    movie = await get_movie_or_404(db, movie_id)

    try:
        await db.delete(movie)
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Unable to delete movie.",
        ) from exc

    return Response(status_code=204)


@router.patch(
    "/movies/{movie_id}/",
    response_model=MessageSchema,
)
async def update_movie(
        movie_id: int,
        movie_data: MovieUpdateSchema,
        db: AsyncSession = Depends(get_db),
):
    movie = await get_movie_or_404(db, movie_id)
    updates = movie_data.model_dump(exclude_unset=True)

    for field_name, value in updates.items():
        setattr(movie, field_name, value)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid input data.",
        ) from exc

    return {"detail": "Movie updated successfully."}
