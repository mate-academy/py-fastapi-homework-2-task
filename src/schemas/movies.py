import calendar
import datetime
from typing import Optional

import pycountry
from pydantic import BaseModel, ConfigDict, Field, field_validator

from database.models import MovieStatusEnum


def validate_future_date(value: datetime.date) -> datetime.date:
    if value is None:
        return value
    today = datetime.date.today()
    try:
        max_date = today.replace(year=today.year + 1)
    except ValueError:
        max_date = today.replace(
            year=today.year + 1,
            day=calendar.monthrange(today.year + 1, today.month)[1],
        )
    if value > max_date:
        raise ValueError("Date must not be more than one year in the future.")
    return value


class CountrySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: Optional[str] = None


class GenreSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class ActorSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LanguageSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class MovieListItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: datetime.date
    score: float
    overview: str


class MovieListResponseSchema(BaseModel):
    movies: list[MovieListItemSchema]
    prev_page: Optional[str]
    next_page: Optional[str]
    total_pages: int
    total_items: int


class MovieDetailSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: datetime.date
    score: float
    overview: str
    status: MovieStatusEnum
    budget: float
    revenue: float
    country: CountrySchema
    genres: list[GenreSchema]
    actors: list[ActorSchema]
    languages: list[LanguageSchema]


class MovieCreateSchema(BaseModel):
    name: str = Field(max_length=255)
    date: datetime.date
    score: float = Field(ge=0, le=100)
    overview: str
    status: MovieStatusEnum
    budget: float = Field(ge=0)
    revenue: float = Field(ge=0)
    country: str = Field(min_length=3, max_length=3)
    genres: list[str]
    actors: list[str]
    languages: list[str]

    _validate_date = field_validator("date")(validate_future_date)

    @field_validator("country")
    @classmethod
    def validate_country_code(cls, value: str) -> str:
        country_code = value.upper()
        if pycountry.countries.get(alpha_3=country_code) is None:
            raise ValueError("Country must be a valid ISO 3166-1 alpha-3 code.")
        return country_code


class MovieUpdateSchema(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    date: Optional[datetime.date] = None
    score: Optional[float] = Field(default=None, ge=0, le=100)
    overview: Optional[str] = None
    status: Optional[MovieStatusEnum] = None
    budget: Optional[float] = Field(default=None, ge=0)
    revenue: Optional[float] = Field(default=None, ge=0)
