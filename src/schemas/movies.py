import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from database.models import MovieStatusEnum
from schemas.countries import ISO_ALPHA2_TO_ALPHA3, ISO_ALPHA3_CODES

MAX_RELEASE_DELAY = datetime.timedelta(days=365)


def validate_country_code(value: str) -> str:
    """Accept only real ISO 3166-1 codes.

    Alpha-3 ("USA") is the format from the task description. Alpha-2 ("US")
    is mapped to alpha-3 only to check that it is a real country: it is stored
    as given, because the seed dataset and the provided tests use alpha-2 codes.
    """
    code = value.strip().upper()
    alpha3 = ISO_ALPHA2_TO_ALPHA3.get(code) if len(code) == 2 else code
    if alpha3 not in ISO_ALPHA3_CODES:
        raise ValueError("Country must be a valid ISO 3166-1 alpha-3 (or alpha-2) code.")
    return code


def validate_release_date(value: datetime.date) -> datetime.date:
    if value > datetime.date.today() + MAX_RELEASE_DELAY:
        raise ValueError("The date must not be more than one year in the future.")
    return value


class MovieListItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: datetime.date
    score: float
    overview: str


class MovieListResponseSchema(BaseModel):
    movies: list[MovieListItemSchema]
    prev_page: Optional[str] = None
    next_page: Optional[str] = None
    total_pages: int
    total_items: int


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
    name: str = Field(min_length=1, max_length=255)
    date: datetime.date
    score: float = Field(ge=0, le=100)
    overview: str
    status: MovieStatusEnum
    budget: float = Field(ge=0)
    revenue: float = Field(ge=0)
    country: str
    genres: list[str] = Field(default_factory=list)
    actors: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)

    _check_date = field_validator("date")(validate_release_date)
    _check_country = field_validator("country")(validate_country_code)


class MovieUpdateSchema(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    date: Optional[datetime.date] = None
    score: Optional[float] = Field(default=None, ge=0, le=100)
    overview: Optional[str] = None
    status: Optional[MovieStatusEnum] = None
    budget: Optional[float] = Field(default=None, ge=0)
    revenue: Optional[float] = Field(default=None, ge=0)

    @field_validator("date")
    @classmethod
    def check_date(cls, value: Optional[datetime.date]) -> Optional[datetime.date]:
        return value if value is None else validate_release_date(value)
