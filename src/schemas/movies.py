import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from database.models import MovieStatusEnum


class Genre(BaseModel):
    id: int
    name: str
    model_config = ConfigDict(from_attributes=True)


class Actor(BaseModel):
    id: int
    name: str
    model_config = ConfigDict(from_attributes=True)


class Country(BaseModel):
    id: int
    code: str
    name: str | None = None
    model_config = ConfigDict(from_attributes=True)


class Language(BaseModel):
    id: int
    name: str
    model_config = ConfigDict(from_attributes=True)


class MovieListItemSchema(BaseModel):
    id: int
    name: str
    date: datetime.date
    score: float
    overview: str
    model_config = ConfigDict(from_attributes=True)


class MovieDetailSchema(MovieListItemSchema):
    status: MovieStatusEnum
    budget: float
    revenue: float
    country: Country
    genres: list[Genre]
    actors: list[Actor]
    languages: list[Language]


class MovieListResponseSchema(BaseModel):
    movies: list[MovieListItemSchema]
    prev_page: str | None
    next_page: str | None
    total_pages: int
    total_items: int


class MovieCreateSchema(BaseModel):
    name: str = Field(max_length=255)
    score: float = Field(ge=0, le=100)
    budget: float = Field(ge=0)
    revenue: float = Field(ge=0)
    status: MovieStatusEnum
    date: datetime.date
    overview: str
    country: str = Field(pattern=r"^[A-Z]{2,3}$")
    genres: list[str]
    languages: list[str]
    actors: list[str]

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: datetime.date) -> datetime.date:
        if datetime.date.today() + datetime.timedelta(days=365) < value:
            raise ValueError("Release date cannot be more than one year in the future.")
        return value


class MovieUpdateSchema(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    score: float | None = Field(default=None, ge=0, le=100)
    budget: float | None = Field(default=None, ge=0)
    revenue: float | None = Field(default=None, ge=0)
    status: MovieStatusEnum | None = None
    overview: str | None = None
    date: datetime.date | None = None

    @field_validator("*")
    @classmethod
    def forbid_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null.")
        return value

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: datetime.date | None) -> datetime.date | None:
        if value is not None:
            if datetime.date.today() + datetime.timedelta(days=365) < value:
                raise ValueError("Release date cannot be more than one year in the future.")
        return value
