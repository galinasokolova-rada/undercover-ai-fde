"""Reproduce the notebook baselines and the Day 4 evidence-only variant."""

import json

from .contracts import BaselineRequest, ClaimType, DevelopmentInputs

_INSTRUCTIONS = (
    "You are a claims handler at UnderCover Travel Insurance.\n"
    "Decide the claim you are given, using the policy wording below and the "
    "customer's policy record.\n\n"
    "Choose one decision:\n"
    "- approve: the wording covers the claim and the required documents are attached. "
    "Work out the payout using {payment}.\n"
    "- decline: the wording does not cover the claim.\n"
    "- refer: a colleague needs to look at it, because a required document is missing, "
    "or the story and the documents disagree, or the wording does not settle the "
    "question.\n"
)

_BENEFITS: dict[ClaimType, str] = {
    "trip_cancellation": "Cancellation and Interruption",
    "trip_interruption": "Cancellation and Interruption",
    "trip_delay": "Trip Delay",
    "baggage_delay": "Baggage Delay",
    "baggage": "Baggage",
    "passport": "Passport",
    "emergency_medical": "Emergency Medical",
}


def _request(
    instructions: str, wording: str, policy_json: str, claim_json: str
) -> BaselineRequest:
    return BaselineRequest(
        messages=[
            {"role": "system", "content": f"{instructions}\n{wording}\n"},
            {
                "role": "user",
                "content": f"# Policy record\n\n{policy_json}\n\n"
                f"# Claim\n\n{claim_json}\n",
            },
        ]
    )


def build_b2(inputs: DevelopmentInputs, claim_id: str) -> BaselineRequest:
    """Build Ed's Day 2 prompt with the full wording and complete records."""
    claim = inputs.claims[claim_id]
    policy = inputs.policies[claim["policy_id"]]
    return _request(
        _INSTRUCTIONS.format(payment="section 10"),
        inputs.policy_wording,
        json.dumps(policy, indent=2),
        json.dumps(claim, indent=2),
    )


def _b4_wording(source: str, claim_type: ClaimType, has_add_ons: bool) -> str:
    opening, *parts = source.split("\n## ")
    sections = {part.split("\n")[0].strip(): "## " + part for part in parts}
    headings = ["Limits", _BENEFITS[claim_type]]
    if has_add_ons:
        headings.append("Add-ons")
    headings += ["Never covered", "Payment", "Claims"]
    try:
        return "\n\n".join(
            [opening.strip(), *(sections[heading].strip() for heading in headings)]
        )
    except KeyError as error:
        raise ValueError(
            f"Day 4 short wording is missing the {error.args[0]} heading"
        ) from error


def _build_day4(
    inputs: DevelopmentInputs, claim_id: str, *, restore_documents: bool
) -> BaselineRequest:
    claim = inputs.claims[claim_id]
    policy = inputs.policies[claim["policy_id"]]
    record = {
        key: value
        for key, value in policy.items()
        if key not in {"policy_id", "customer_id", "sold_through", "status"}
    }
    details = {
        key: value
        for key, value in claim.items()
        if key not in {"policy_id", "customer_id", "status"}
    }
    details["documents"] = [
        {
            "name": doc["name"],
            "type": doc["type"],
            **({"content": doc["content"]} if restore_documents else {}),
        }
        for doc in claim["documents"]
    ]
    return _request(
        _INSTRUCTIONS.format(payment="the Payment section"),
        _b4_wording(inputs.short_wording, claim["claim_type"], bool(policy["add_ons"])),
        json.dumps(record),
        json.dumps(details),
    )


def build_b4(inputs: DevelopmentInputs, claim_id: str) -> BaselineRequest:
    """Build Ed's Day 4 prompt with selected wording and a document inventory."""
    return _build_day4(inputs, claim_id, restore_documents=False)


def build_e1(inputs: DevelopmentInputs, claim_id: str) -> BaselineRequest:
    """Build the Day 4 prompt with original document bodies restored."""
    return _build_day4(inputs, claim_id, restore_documents=True)
