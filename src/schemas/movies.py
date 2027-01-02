import datetime

from pydantic import BaseModel, Field, ConfigDict


class MovieCreate(BaseModel):
    name: str
    date: datetime.date
    score: float
    overview: str
    status: str
    budget: float
    revenue: float
    country: str
    genres: list[str]
    actors: list[str]
    languages: list[str]


class MovieUpdate(BaseModel):
    name: str | None = None
    date: datetime.date | None = None
    score: float | None = None
    overview: str | None = None
    status: str | None = None
    budget: float | None = None
    revenue: float | None = None


class MovieDetailsForList(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: datetime.date
    score: float
    overview: str


class MovieList(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    movies: list[MovieDetailsForList]
    prev_page: str | None
    next_page: str | None
    total_pages: int
    total_items: int


class CountryForMovie(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str | None = None


class GenreForMovie(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class ActorForMovie(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LanguageForMovie(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class MovieDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: datetime.date
    score: float
    overview: str
    status: str
    budget: float
    revenue: float
    country: CountryForMovie
    genres: list[GenreForMovie]
    actors: list[ActorForMovie]
    languages: list[LanguageForMovie]
