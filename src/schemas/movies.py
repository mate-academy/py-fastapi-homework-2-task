import datetime

from pydantic import BaseModel, Field


class MovieCreate(BaseModel):
    name: str = Field(..., max_length=255)
    date: datetime.date
    score: float = Field(..., ge=0, le=100)
    overview: str
    status: str
    budget: float = Field(..., ge=0)
    revenue: float = Field(..., ge=0)
    country: str
    genres: list[str]
    actors: list[str]
    languages: list[str]


class MovieUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    date: datetime.date | None = None
    score: float | None = Field(default=None, ge=0, le=100)
    overview: str | None = None
    status: str | None = None
    budget: float | None = Field(default=None, ge=0)
    revenue: float | None = Field(default=None, ge=0)


class MovieDetailsForList(BaseModel):
    id: int
    name: str
    date: datetime.date
    score: float
    overview: str


class MovieList(BaseModel):
    movies: list[MovieDetailsForList]
    prev_page: str | None
    next_page: str | None
    total_pages: int
    total_items: int


class CountryForMovie(BaseModel):
    id: int
    code: str
    name: str | None = None


class GenreForMovie(BaseModel):
    id: int
    name: str


class ActorForMovie(BaseModel):
    id: int
    name: str


class LanguageForMovie(BaseModel):
    id: int
    name: str


class MovieDetails(BaseModel):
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
