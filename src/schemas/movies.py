import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from database.models import MovieStatusEnum


class CountryResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str | None = None


class NamedEntityResponseSchema(BaseModel):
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
    prev_page: str | None
    next_page: str | None
    total_pages: int
    total_items: int


def _validate_max_release_date(value: datetime.date) -> datetime.date:
    today = datetime.date.today()
    try:
        max_date = today.replace(year=today.year + 1)
    except ValueError:
        max_date = today.replace(year=today.year + 1, day=28)
    if value > max_date:
        raise ValueError(
            "Release date cannot be more than one year in the future."
        )
    return value


class MovieCreateRequestSchema(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    date: datetime.date
    score: float = Field(..., ge=0, le=100)
    overview: str = Field(..., min_length=1)
    status: MovieStatusEnum
    budget: float = Field(..., ge=0)
    revenue: float = Field(..., ge=0)
    country: str = Field(..., min_length=2, max_length=3)
    genres: list[str] = Field(default_factory=list)
    actors: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)

    @field_validator("date")
    @classmethod
    def validate_release_date(cls, value: datetime.date) -> datetime.date:
        return _validate_max_release_date(value)

    @field_validator("country")
    @classmethod
    def validate_country_code(cls, value: str) -> str:
        return value.strip().upper()


class MovieUpdateRequestSchema(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    date: datetime.date | None = None
    score: float | None = Field(default=None, ge=0, le=100)
    overview: str | None = Field(default=None, min_length=1)
    status: MovieStatusEnum | None = None
    budget: float | None = Field(default=None, ge=0)
    revenue: float | None = Field(default=None, ge=0)

    @field_validator("date")
    @classmethod
    def validate_release_date(cls, value: datetime.date | None) -> datetime.date | None:
        if value is None:
            return None
        return _validate_max_release_date(value)

    @model_validator(mode="before")
    @classmethod
    def reject_explicit_nulls(cls, data: object) -> object:
        if isinstance(data, dict):
            for field_name in cls.model_fields:
                if field_name in data and data[field_name] is None:
                    raise ValueError(f"Field '{field_name}' cannot be null.")
        return data


class MovieDetailResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: datetime.date
    score: float
    overview: str
    status: str
    budget: float
    revenue: float
    country: CountryResponseSchema | None
    genres: list[NamedEntityResponseSchema]
    actors: list[NamedEntityResponseSchema]
    languages: list[NamedEntityResponseSchema]


class DetailMessageSchema(BaseModel):
    detail: str
