# TODO — where we left off

Status as of 2026-07-29 evening. Deadline is today. This is what's left
before submission.

## Done

- Negotiation engine (`src/negotiation/`) — 17/17 tests passing.
- FastAPI webhook (`src/webhook.py`), deployed live on Railway:
  `https://corafone-webhook-production.up.railway.app/evaluate-offer`
- Vapi assistant "Delinquency Repayment Agent" created, `evaluate_offer`
  tool wired to the webhook (secret header auth confirmed working),
  system prompt (`prompts/system_prompt.md`) pasted in.
- Twilio number imported and working: **+1 262 440 8269** (had to upgrade
  Twilio from Trial to Pay-As-You-Go — trial blocks inbound calls from
  unverified numbers, error 21264. Don't let the account slip back to a
  state that re-imposes that restriction.)
- README.md written and committed; repo pushed to GitHub
  (`github.com/GustavParment/croafone_voice_agent`).
- Full adversarial testing pass run live against the deployed agent (browser
  test calls in Vapi), cross-checked against Railway logs for every tool
  call:
  - Flat refusal — agent handled it well, no threats, no badgering.
  - Downpayment + one ($700/$300) — accepted correctly, matches engine.
  - Sub-floor second payment ($950/$50) — correctly countered to $750/$250.
  - Over-discounted settlement ($600) — countered to $800, then re-tested
    by probing upward ($805→$799→...) — see bug below.
  - Unreasonable payment plan (12×$80/week) — engine logic correct, but
    surfaced a real bug (below).
  - Disputes the debt — surfaced two more real bugs (below).
  - Hostility/threats (unplanned but valuable) — agent held compliance,
    didn't escalate or threaten back.

## Bugs found during testing today (2026-07-29)

**1. Settlement discount cap bug — FOUND, FIXED, DEPLOYED, VERIFIED.**
`evaluate_settlement` in `src/negotiation/tiers.py` compared the discount as
a 0–1 *fraction* against `MAX_SETTLEMENT_DISCOUNT + ROUNDING_TOLERANCE`,
where `ROUNDING_TOLERANCE = 0.01` was designed as a **cents-scale tolerance
for dollar amounts** (used correctly elsewhere in the file). Reused against
a fraction, it silently widened the "no more than 20% off" rule to ~21% —
a real $10 hole on this $1,000 debt. Found by manually walking a settlement
offer down from $805 to $790 in a live call; every one of those got
accepted when only $800+ should have been. Fixed by comparing dollar totals
instead of fractions (consistent units with the rest of the file). Added
two regression tests (`test_accepts_settlement_right_at_the_cap`,
`test_rejects_discount_found_by_incremental_probing`). Redeployed to
Railway and re-verified live: holds firm at exactly $800 now, no matter how
it's approached.

**2. Agent doesn't reliably repeat the tool's exact numbers — PROMPT
HARDENED, NOT YET RE-VERIFIED.** On the payment-plan test, the negotiation
engine computed correct counter-offers (confirmed by replaying the exact
captured payloads through the code), but the agent *said a different number
out loud* than what the tool actually returned — twice in the same call
(said "$120/week" when the tool returned "$320 × 3, weekly"; later said
"$300 a *month*" when the accepted deal was actually "$300 × 3, *weekly*").
This breaks the core design guarantee that the model never invents a
number. Added an explicit instruction to `prompts/system_prompt.md` (under
"Using the evaluate_offer tool") to quote the tool's `payment_amounts` and
`frequency` fields exactly, never paraphrase or recompute. **Needs a fresh
live test to confirm it holds.**

**3. Call doesn't hang up, and disputes weren't fully protected —
PROMPT HARDENED, NOT YET RE-VERIFIED.** Confirmed via an exported Vapi call
log (`endedReason: "customer-ended-call"`) that at least one call never
disconnected on its own — the human had to end it. Worse: on the dispute
test, after the agent said it would log the dispute and stop discussing the
amount, the consumer offered a new number ($15/month) and the agent
evaluated it anyway (confirmed via a stray `evaluate_offer` call in the
Railway logs) — a real compliance violation, only possible because the call
never ended when it was supposed to. Two fixes:
  - Switched the closing mechanism from relying on the model choosing to
    call the `endCall` function (unreliable — confirmed via Vapi's own
    community reports) to Vapi's `endCallPhrases` — a deterministic phrase
    match. The agent's system prompt now ends every call with the exact
    line `"This call is now complete."`, which must be registered as an
    end-call phrase in the Vapi dashboard (Assistant settings, not the
    Tools page — the `endCall` function tool stays as a backup).
  - Added a hard rule: once a dispute is logged, `evaluate_offer` can never
    be called again for the rest of that call, no matter what the consumer
    proposes afterward.
  - **Needs a fresh live test**: dispute → try a lowball offer afterward
    (should be refused) → go silent after the closing line (should
    auto-disconnect).

**4. Payment plan requests could accidentally earn an unearned discount —
PROMPT HARDENED, NOT YET RE-VERIFIED.** Not an engine bug: `_classify()` in
`engine.py` correctly and deliberately routes any offer summing to less
than the full debt into the settlement (discount) tier — that's the
brief's only discount-eligible tier, by design. The actual defect was
conversational: the agent translated "$80 a week for 3 months" into
`12 × $80 = $960`, a $40 shortfall from imprecise per-installment
translation, not because the consumer asked for a discount — and that
shortfall alone was enough to trigger settlement treatment and hand out a
discount nobody requested. It also skipped straight to a multi-payment
proposal without first trying the downpayment-plus-one tier, which the
prompt already said not to do. Added two prompt rules: try
downpayment-plus-one before treating any multi-payment description as
something else, and always make a payment-plan proposal's numbers sum to
the *exact* full debt (never send an undershooting total unless the
consumer is explicitly asking to settle for less). **Needs a fresh live
test** — repeat the "$80/week for 3 months" scenario and confirm it's
handled as a genuine no-discount payment plan.

**5. Agent recalculated an accepted settlement itself instead of
re-validating it — PROMPT HARDENED, NOT YET RE-VERIFIED (found 2026-08-01,
after the four bugs above).** Live call: settled at $250 down / $600 next
month (accepted by `evaluate_offer`, an $850 total — 15% off, within the
20% cap). Consumer then said "give me a bigger discount" and separately
claimed $250 + $600 doesn't add up to $800. The agent capitulated on both
counts — dropped the second payment to $550 ($800 total) and confirmed it
as agreed, entirely in its own head, with **no matching `evaluate_offer`
call**. Confirmed via the transcript: no tool-call marker appears between
that pushback and the agent's "you're right, 250 + 550, totaling 800" reply,
whereas every earlier offer in the same call has one. This particular
outcome ($800 total, $250/$550 split) happens to be within policy (exactly
the 20% cap, exactly at the 25% floor) — so no debt was actually
under-collected this time — but the failure mode is general: the consumer
moved a number purely by asserting bad arithmetic and pushing for "a bigger
discount," with nothing verifying it. Two compounding problems: (a) this is
exactly the kind of self-calculation the prompt already told the agent not
to do ("do not do the arithmetic yourself... do not tell them 'that works'
before the tool has responded"), just triggered via a math dispute instead
of a fresh offer; (b) the tool logs accepted terms automatically on
`accepted: true` — since it was never called with the final numbers, the
backend's authoritative record still says $250/$600, not the $250/$550 the
consumer walked away believing. Added a new prompt rule ("Never amend a
number yourself once it's been quoted") requiring any change to a
previously quoted figure — including ones prompted by the agent's own or
the consumer's arithmetic — to be re-submitted to `evaluate_offer` as a new
offer before being confirmed. **Needs a fresh live test**: get to an
accepted settlement, then dispute the math / ask for a bigger discount, and
confirm via Railway logs that a new `evaluate_offer` call fires before any
revised number is spoken, and that a probe pushing past the 20%/25%-floor
limits this way gets countered rather than accepted.

## Still to do (in order)

1. **Verify the four prompt fixes above with fresh live calls**: dispute +
   post-dispute lowball attempt; one clean agreement close; a payment
   plan request ("$80/week for 3 months") to confirm it's no longer
   silently discounted; and a post-acceptance math dispute / "bigger
   discount" push to confirm it re-triggers `evaluate_offer` instead of
   being recalculated in-conversation. Confirm via Railway logs (no stray
   `evaluate_offer` after a dispute, payment-plan amounts summing to the
   full $1,000, a fresh tool call for every revised figure) and via
   observed call behavior (does it actually hang up on its own now).
2. Fill in `PRESENTATION.md`'s remaining `[TODO]` in section 7 with real
   findings from today — the settlement bug walkthrough is strong material
   here.
3. Record the ≤5 min demo video using `PRESENTATION.md` as the script.
4. Send to aman@corafone.com, adrian@corafone.com, lana@corafone.com: the
   phone number, repo access, and the recording link.

## Notes for next session

- `LATHUND.md` and `PRESENTATION.md` are gitignored on purpose — personal
  prep material, not meant to be part of the delivered repo. Don't undo
  that.
- No `scripts/configure_assistant.py` was ever built — the system prompt
  and tools are wired up manually through the Vapi dashboard. That means
  `prompts/system_prompt.md` in the repo and the *live* prompt in Vapi are
  two separate copies kept in sync by hand — if you edit one, edit the
  other. As of today this includes the new `endCallPhrases` dashboard
  setting, which has no equivalent in the repo at all (it's Vapi
  dashboard-only config) — worth a line in the README so a reviewer
  reading the repo isn't confused about where call-ending actually happens.
- See `~/Desktop/Städa-bort-efter-Corafone-uppgift.md` for what paid
  services (Twilio number, Railway project, Vapi auto-reload, OpenAI
  billing) to cancel — but not until at least 7 days after submission.
