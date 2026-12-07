"""Development record shapes and the original notebook response format."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, NotRequired

from pydantic import AfterValidator, BaseModel, Field, with_config
from typing_extensions import TypedDict


def _nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("a nonblank value is required")
    return value


def _calendar_date(value: str) -> str:
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("date must use YYYY-MM-DD")
    return value


def _money(value: int | float) -> int | float:
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0 or 100 % amount.as_integer_ratio()[1]:
        raise ValueError(
            "monetary amount must be finite, nonnegative and in whole cents"
        )
    return value


Nonblank = Annotated[str, AfterValidator(_nonblank)]
DateText = Annotated[str, AfterValidator(_calendar_date)]
Money = Annotated[int | float, AfterValidator(_money)]
Hours = Annotated[int, Field(ge=0)]
ClaimType = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]


@with_config(extra="forbid")
class ClaimItem(TypedDict):
    description: Nonblank
    category: Nonblank
    amount: Money


@with_config(extra="forbid")
class Document(TypedDict):
    name: Nonblank
    type: Nonblank
    content: str


@with_config(extra="forbid")
class Claim(TypedDict):
    claim_id: Nonblank
    policy_id: Nonblank
    customer_id: Nonblank
    claim_type: ClaimType
    submitted_on: DateText
    incident_date: DateText
    incident_location: Nonblank
    summary: str
    story: str
    items: list[ClaimItem]
    amount_claimed: Money
    documents: list[Document]
    status: Nonblank


@with_config(extra="forbid")
class Trip(TypedDict):
    destination: Nonblank
    departs_on: DateText
    returns_on: DateText
    trip_cost: Money


@with_config(extra="forbid")
class Policy(TypedDict):
    policy_id: Nonblank
    customer_id: Nonblank
    plan: Nonblank
    add_ons: list[Nonblank]
    purchased_on: DateText
    sold_through: Nonblank
    trip: Trip
    travelers: list[Nonblank]
    status: Nonblank


@with_config(extra="forbid")
class Plan(TypedDict):
    plan: Nonblank
    name: Nonblank
    trip_cancellation_max: Money
    trip_delay_waiting_hours: Hours
    trip_delay_max: Money
    baggage_delay_waiting_hours: Hours
    baggage_delay_max: Money
    baggage_max: Money
    per_item_limit: Money
    passport_max: Money
    emergency_medical_max: Money
    deductible: Money


@with_config(extra="forbid")
class AddOn(TypedDict):
    add_on: Nonblank
    name: Nonblank
    effect: Nonblank
    electronics_per_item_limit: NotRequired[Money]


@with_config(extra="forbid")
class PlanCatalogue(TypedDict):
    plans: list[Plan]
    deductible_applies_to: list[ClaimType]
    add_ons: list[AddOn]


@dataclass(frozen=True, slots=True)
class DevelopmentInputs:
    claims: dict[str, Claim]
    policies: dict[str, Policy]
    plans: PlanCatalogue
    policy_wording: str
    short_wording: str


class Message(TypedDict):
    role: Literal["system", "user"]
    content: str


class ClaimDecision(BaseModel):
    """A claims handler's decision on one claim."""

    rationale: str = Field(
        description="2-3 sentences to explain the decision along with the relevant "
        "section of the policy"
    )
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(
        description="The amount to pay in US dollars, or 0 for a decline or a referral"
    )


@dataclass(frozen=True, slots=True)
class BaselineRequest:
    messages: list[Message]
    response_format: type[ClaimDecision] = ClaimDecision
