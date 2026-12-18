from datetime import date as Date
from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from database.models import MovieStatusEnum

MovieName = Annotated[str, Field(min_length=1, max_length=255)]
RelatedName = Annotated[str, Field(min_length=1, max_length=255)]
Score = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
Money = Annotated[
    Decimal,
    Field(
        ge=0,
        max_digits=15,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]
Revenue = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class MovieInputBase(BaseModel):
    @field_validator("date", check_fields=False)
    @classmethod
    def validate_release_date(cls, value: Date | None) -> Date | None:
        if value is None:
            return value

        today = Date.today()

        try:
            latest_date = today.replace(year=today.year + 1)
        except ValueError:
            latest_date = today.replace(year=today.year + 1, day=28)

        if value > latest_date:
            raise ValueError(
                "Release date must not be more than one year in the future."
            )

        return value


class MovieCreateSchema(MovieInputBase):
    name: MovieName
    date: Date
    score: Score
    overview: str
    status: MovieStatusEnum
    budget: Money
    revenue: Revenue
    country: str = Field(pattern=r"^[A-Z]{3}$")
    genres: list[RelatedName]
    actors: list[RelatedName]
    languages: list[RelatedName]


class MovieUpdateSchema(MovieInputBase):
    name: MovieName | None = None
    date: Date | None = None
    score: Score | None = None
    overview: str | None = None
    status: MovieStatusEnum | None = None
    budget: Money | None = None
    revenue: Revenue | None = None

    @model_validator(mode="after")
    def reject_explicit_nulls(self):
        for field_name in self.model_fields_set:
            if getattr(self, field_name) is None:
                raise ValueError(f"{field_name} must not be null.")

        return self


class ORMBaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RelatedEntitySchema(ORMBaseSchema):
    id: int
    name: str


class CountrySchema(ORMBaseSchema):
    id: int
    code: str
    name: str | None


class MovieListItemSchema(ORMBaseSchema):
    id: int
    name: str
    date: Date
    score: float
    overview: str


class MovieDetailSchema(MovieListItemSchema):
    status: MovieStatusEnum
    budget: float
    revenue: float
    country: CountrySchema
    genres: list[RelatedEntitySchema]
    actors: list[RelatedEntitySchema]
    languages: list[RelatedEntitySchema]


class MovieListResponseSchema(BaseModel):
    movies: list[MovieListItemSchema]
    prev_page: str | None
    next_page: str | None
    total_pages: int
    total_items: int


class MessageSchema(BaseModel):
    detail: str
