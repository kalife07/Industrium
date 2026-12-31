import re
from decimal import Decimal
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    WithJsonSchema,
)
from pydantic.alias_generators import to_camel

# Amounts and rates travel as strings, so no client ever turns them into a float.
Money = Annotated[
    Decimal,
    PlainSerializer(lambda amount: f"{amount:.2f}", when_used="json"),
    WithJsonSchema({"type": "string", "examples": ["500.00"]}),
]
AMOUNT = r"^[0-9]{1,16}(\.[0-9]{1,2})?$"


RATE = r"^[0-9]{1,14}(\.[0-9]{1,4})?$"


def _amount_text(value: object) -> object:
    if not isinstance(value, str) or not re.fullmatch(AMOUNT, value):
        raise ValueError('Send an amount as text, such as "500.00"')
    return value


MoneyInput = Annotated[
    Decimal,
    BeforeValidator(_amount_text),
    Field(gt=0),
    WithJsonSchema({"type": "string", "pattern": AMOUNT, "examples": ["500.00"]}),
]


def _rate_text(value: object) -> object:
    if not isinstance(value, str) or not re.fullmatch(RATE, value):
        raise ValueError('Send a rate as text, such as "89500"')
    return value


Rate = Annotated[
    Decimal,
    PlainSerializer(lambda rate: f"{rate:.4f}", when_used="json"),
    WithJsonSchema({"type": "string", "examples": ["89500.0000"]}),
]
RateInput = Annotated[
    Decimal,
    BeforeValidator(_rate_text),
    Field(gt=0),
    WithJsonSchema({"type": "string", "pattern": RATE, "examples": ["89500"]}),
]

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Phone = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^\+[1-9][0-9]{6,14}$"),
    Field(examples=["+96170123456"]),
]


class Output(BaseModel):
    """camelCase in JSON, snake_case in Python."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class Input(BaseModel):
    """Unknown fields are refused, so nobody can slip in an organizationId."""

    model_config = ConfigDict(alias_generator=to_camel, extra="forbid")


def not_sent() -> Any:
    """Default of a PATCH field that may be left out but not cleared. Read with exclude_unset."""
    return None
