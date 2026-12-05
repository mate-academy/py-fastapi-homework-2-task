from datetime import date
from typing import Optional, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_COUNTRIES = {
    "US", "USA", "UA", "UKR", "GB", "GBR", "CA", "CAN",
    "FR", "FRA", "DE", "DEU", "PL", "POL", "AU", "AUS",
    "ES", "ESP", "JP", "JPN", "CN", "CHN", "IT", "ITA"
}


class CountrySchema(BaseModel):
    id: int
    code: str
    name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class GenreSchema(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class ActorSchema(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class LanguageSchema(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class MovieListItemSchema(BaseModel):
    id: int
    name: str
    date: date
    score: float
    overview: str

    model_config = ConfigDict(from_attributes=True)


class MovieListResponseSchema(BaseModel):
    movies: list[MovieListItemSchema]
    prev_page: Optional[str] = None
    next_page: Optional[str] = None
    total_pages: int
    total_items: int

    model_config = ConfigDict(from_attributes=True)


class MovieDetailSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: date
    score: float
    overview: str
    status: str
    budget: float
    revenue: float
    country: CountrySchema
    genres: list[GenreSchema]
    actors: list[ActorSchema]
    languages: list[LanguageSchema]


class MovieCreateSchema(BaseModel):
    name: str = Field(..., max_length=255)
    date: date
    score: float = Field(..., ge=0, le=100)
    overview: str
    status: Literal["Released", "Post Production", "In Production"]
    budget: float = Field(..., ge=0)
    revenue: float = Field(..., ge=0)
    country: str
    genres: list[str]
    actors: list[str]
    languages: list[str]

    @field_validator("country")
    @classmethod
    def validate_country_code(cls, value: str) -> str:
        value = value.upper()
        if value not in VALID_COUNTRIES:
            raise ValueError("Country must be a valid ISO 3166-1 country code.")
        return value

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: date) -> date:
        today = date.today()
        try:
            max_date = today.replace(year=today.year + 1)
        except ValueError:
            max_date = today.replace(year=today.year + 1, day=28)

        if value > max_date:
            raise ValueError("Release date cannot be more than one calendar year in the future.")
        return value


class MovieUpdateSchema(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    date: Optional[date] = None
    score: Optional[float] = Field(None, ge=0, le=100)
    overview: Optional[str] = None
    status: Optional[Literal["Released", "Post Production", "In Production"]] = None
    budget: Optional[float] = Field(None, ge=0)
    revenue: Optional[float] = Field(None, ge=0)
