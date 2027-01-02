import datetime
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict, field_validator

from database.models import MovieStatusEnum


class MovieCreate(BaseModel):
    name: str = Field(..., max_length=255)
    date: datetime.date
    score: float = Field(..., ge=0, le=100)
    overview: str
    status: MovieStatusEnum
    budget: float = Field(..., ge=0)
    revenue: float = Field(..., ge=0)
    country: str
    genres: list[str]
    actors: list[str]
    languages: list[str]

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: datetime.date) -> datetime.date:
        if value > datetime.date.today() + datetime.timedelta(days=365):
            raise ValueError("Date cannot be more than one year in the future.")
        return value


class MovieUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    date: Optional[datetime.date] = Field(default=None)
    score: Optional[float] = Field(default=None, ge=0, le=100)
    overview: str | None = None
    status: Optional[MovieStatusEnum] = None
    budget: Optional[float] = Field(default=None, ge=0)
    revenue: Optional[float] = Field(default=None, ge=0)

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: datetime.date) -> datetime.date:
        if value is not None and value > datetime.date.today() + datetime.timedelta(days=365):
            raise ValueError("Date cannot be more than one year in the future.")
        return value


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
