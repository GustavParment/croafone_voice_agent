"""FastAPI webhook exposing evaluate_offer as a Vapi custom tool.

Vapi calls this mid-call whenever the consumer proposes a payment amount.
The request/response shape follows Vapi's tool-call webhook contract:
https://docs.vapi.ai/tools/custom-tools
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request

from negotiation import Decision, Frequency, ProposedOffer, evaluate_offer

load_dotenv()

VAPI_SERVER_SECRET = os.environ.get("VAPI_SERVER_SECRET")
if not VAPI_SERVER_SECRET:
    raise RuntimeError(
        "VAPI_SERVER_SECRET is not set — refusing to start without webhook auth."
    )
AGREEMENTS_LOG_PATH = Path(os.environ.get("AGREEMENTS_LOG_PATH", "agreements.jsonl"))

logger = logging.getLogger("webhook")
logging.basicConfig(level=logging.INFO)

app = FastAPI()


def _log_agreement(decision: Decision) -> None:
    """Append an accepted agreement. Destination doesn't matter to the brief —
    a flat append-only file is enough to prove what was agreed and when."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tier": decision.tier.value,
        "total_debt": decision.offer.total_debt,
        "payment_amounts": list(decision.offer.payment_amounts),
        "frequency": decision.offer.frequency.value if decision.offer.frequency else None,
    }
    with AGREEMENTS_LOG_PATH.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    logger.info("Logged agreement: %s", entry)


def _parse_offer(arguments: dict) -> ProposedOffer:
    frequency = arguments.get("frequency")
    return ProposedOffer(
        total_debt=float(arguments["total_debt"]),
        payment_amounts=tuple(float(a) for a in arguments["payment_amounts"]),
        frequency=Frequency(frequency) if frequency else None,
    )


def _decision_to_result(decision: Decision) -> dict:
    return {
        "accepted": decision.accepted,
        "tier": decision.tier.value,
        "payment_amounts": list(decision.offer.payment_amounts),
        "frequency": decision.offer.frequency.value if decision.offer.frequency else None,
        "reason": decision.reason,
    }


@app.post("/evaluate-offer")
async def evaluate_offer_endpoint(request: Request):
    if request.headers.get("x-vapi-secret") != VAPI_SERVER_SECRET:
        raise HTTPException(status_code=401, detail="Invalid server secret.")

    body = await request.json()
    logger.info("Incoming tool-call payload: %s", body)

    tool_calls = body.get("message", {}).get("toolCallList", [])
    results = []
    for call in tool_calls:
        try:
            offer = _parse_offer(call["function"]["arguments"])
            decision = evaluate_offer(offer)
            if decision.accepted:
                _log_agreement(decision)
            result = _decision_to_result(decision)
        except (KeyError, ValueError) as exc:
            result = {"error": str(exc)}
        results.append({"toolCallId": call["id"], "result": result})

    return {"results": results}


@app.get("/health")
async def health():
    return {"status": "ok"}
