# Delinquency Repayment Agent

A voice AI agent that calls (or, for testing purposes, is called by) a
consumer who is 180+ days delinquent on a $1,000 debt, and negotiates the
highest-value repayment agreement they'll actually honor — without threats,
false urgency, or invented consequences.

Built for the Corafone take-home assignment (see `ASIGNMENT_CORAFONE.md`).

**Live agent:** call **+1 262 440 8269**.

## The rules it enforces

In order of preference:

1. Full payment.
2. The largest possible downpayment + one more payment (no discount).
3. A settlement — up to 20% off, paid over at most 3 installments.
4. A payment plan — no discount, over at most 3 months, paid weekly,
   biweekly, or monthly.

No single payment may ever be less than 25% of the debt. (That floor
mathematically caps every schedule at 4 installments — see
`src/negotiation/rules.py`.)

## Architecture

```
Consumer (phone) → Vapi (STT / voice / phone number, driven by a system
prompt) → mid-call tool call → FastAPI webhook (src/webhook.py) →
negotiation engine (src/negotiation/) → accept / corrected counter-offer →
back to Vapi → spoken to the consumer
```

The core design decision: **the LLM never decides or calculates a dollar
amount itself.** The moment the consumer proposes a number, the agent calls
the `evaluate_offer` tool, which runs deterministic, unit-tested Python —
not a model — to validate or correct it. This is what makes the agent
auditable and impossible to negotiate off its rules mid-call.

Compliance (no threats, no false urgency, no invented consequences, honest
identification, no badgering, no arguing a disputed debt) is enforced
through the system prompt, not the code — see `prompts/system_prompt.md`.

## Repo layout

```
prompts/system_prompt.md   — the assistant's system prompt (source of truth)
src/negotiation/           — the deterministic validation engine
  models.py                 — ProposedOffer / Decision data types
  rules.py                  — every policy constant (25% floor, 20% cap, ...)
  tiers.py                  — one evaluator function per agreement tier
  engine.py                 — classifies an offer's tier, dispatches to it
src/webhook.py              — FastAPI endpoint Vapi calls mid-call
tests/                      — pytest suite for the negotiation engine
Procfile                    — Railway start command
```

## Running it locally

```bash
pip install -r requirements.txt
pytest tests/ -v
```

To run the webhook locally:

```bash
cp .env.example .env   # fill in VAPI_SERVER_SECRET
uvicorn webhook:app --app-dir src --reload --port 8000
```

`GET /health` for a liveness check; `POST /evaluate-offer` is the tool
endpoint Vapi calls (see `src/webhook.py` for the exact payload shape).

## Deployment

The webhook is deployed on Railway (`Procfile` defines the start command).
Environment variables needed on the service: `VAPI_SERVER_SECRET` (must
match the secret configured on the Vapi tool's HTTP headers).

## Vapi setup

The assistant ("Delinquency Repayment Agent") was configured directly in
the Vapi dashboard rather than via a config-as-code script (a time
trade-off given the deadline — see `TODO.md`):

- **Model:** OpenAI gpt-4o
- **Transcriber:** Deepgram nova-3
- **Custom tool `evaluate_offer`:** points at the deployed webhook's
  `/evaluate-offer` endpoint, authenticated via an `x-vapi-secret` HTTP
  header matching `VAPI_SERVER_SECRET`
- **`endCall` function tool:** lets the model end the call as a deliberate
  action.
- **`endCallPhrases`:** set to `["This call is now complete."]` — a
  dashboard-only setting with no equivalent in this repo. The system
  prompt instructs the agent to say that exact sentence as its final line
  every time. Vapi hangs up automatically the instant it hears that phrase,
  regardless of whether the model also remembers to invoke the `endCall`
  function. This exists because relying on the model to *choose* to call
  an end-call function turned out to be unreliable in testing (see
  "What testing found" below) — the phrase match is deterministic and
  doesn't depend on the model deciding anything.
- **System prompt:** the content of `prompts/system_prompt.md` (from
  `## Role and context` onward), pasted into the assistant's system message
- **Phone number:** a Twilio number imported into Vapi and assigned as the
  assistant's inbound handler

Because the prompt and the `endCallPhrases` setting live in the dashboard
rather than being pushed by a script, `prompts/system_prompt.md` and the
live prompt must be kept in sync by hand — if you change one, change the
other.

## Logging

Whenever `evaluate_offer` returns an accepted decision, the webhook appends
it to `agreements.jsonl` (timestamp, tier, amounts, frequency). The
destination doesn't matter per the brief — this is a minimal, sufficient
choice, not a production data store.

## Testing

- `tests/test_negotiation_engine.py` — 17 unit tests for every tier and
  violation case in the negotiation engine (run in isolation, no LLM or
  network involved).
- Adversarial phone-call testing (threats/hostility, lowball offers,
  disputes, refusals, incremental probing) was run manually against the
  live agent, cross-checked against the Railway request logs for every
  tool call — see the recording for a walkthrough and findings.

## What testing found

Adversarial testing surfaced three real issues, in decreasing order of
severity:

1. **A unit-mismatch bug in the settlement cap.** `evaluate_settlement`
   compared a discount *fraction* against a tolerance constant designed for
   *dollar* rounding, which silently widened "no more than 20% off" to
   ~21% — found live by walking a settlement offer down cent by cent.
   Fixed in `src/negotiation/tiers.py`, covered by two new regression
   tests, redeployed, and re-verified live. This is the kind of bug unit
   tests alone wouldn't have caught unless someone thought to test the
   exact boundary — which is why the adversarial phone-call pass mattered
   as much as the test suite.
2. **The model didn't always repeat the tool's exact output.** Twice in
   one call, the agent stated a different amount or frequency than what
   `evaluate_offer` actually returned — a real gap in the core "the LLM
   never invents a number" guarantee, since that guarantee only holds if
   the model faithfully repeats what the tool says. Mitigated with an
   explicit prompt instruction to quote the tool's fields verbatim; this is
   a model-reliability issue, not something code can fully guarantee.
3. **The call didn't reliably hang up, which enabled a compliance gap.**
   Confirmed via an exported call log that at least one call never
   disconnected on its own. On a dispute test, that meant the agent kept
   listening after saying it would stop discussing the debt, and evaluated
   a new offer anyway. Fixed by switching call termination from a
   model-invoked function (unreliable) to Vapi's `endCallPhrases` (a
   deterministic phrase match — see "Vapi setup" above), plus a hard rule
   that `evaluate_offer` can never be called again once a dispute is
   logged.
4. **A payment plan could accidentally turn into an unearned discount.**
   Not an engine bug — `evaluate_offer` correctly treats any proposal that
   sums to less than the full debt as a settlement (the brief's only
   discount-eligible tier), by design. The defect was that the agent
   translated "$80 a week for 3 months" into `12 × $80 = $960` — a $40
   shortfall from imprecise translation, not an actual discount request —
   which was enough on its own to trigger settlement treatment. Fixed with
   a prompt rule: payment-plan proposals must sum to the exact full debt
   unless the consumer is explicitly asking to settle for less.
