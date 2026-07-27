# TODO — where we left off

Status as of 2026-07-27 evening. Everything below is what's left before
submission (deadline: 2026-07-29).

## Done
- Negotiation engine (`src/negotiation/`) — 14/14 tests passing.
- FastAPI webhook (`src/webhook.py`), deployed live on Railway:
  `https://corafone-webhook-production.up.railway.app/evaluate-offer`
- Vapi assistant "Delinquency Repayment Agent" created, `evaluate_offer`
  tool wired to the webhook (secret header auth confirmed working),
  final system prompt (`prompts/system_prompt.md`) pasted in.
- Twilio number imported and working: **+1 262 440 8269** (had to upgrade
  Twilio from Trial to Pay-As-You-Go — trial blocks inbound calls from
  unverified numbers, error 21264. Don't let the account slip back to a
  state that re-imposes that restriction.)
- First real end-to-end phone call worked. Consumer refused to pay
  entirely — agent handled it well (asked once, no threats, no badgering,
  polite close). Transcript saved in Vapi call logs, worth using in the
  presentation.

## Bug found, fix in progress
- **The agent doesn't actually hang up.** It says a closing line but leaves
  the call open (had to hang up manually in testing). Needs the "End Call
  Function" enabled in Vapi's assistant settings (Functions/Advanced tab —
  not yet located/confirmed in the dashboard). The system prompt's Closing
  section was already updated to explicitly instruct ending the call, but
  that only works once the underlying capability is turned on.
- **Next action:** find and enable that toggle, re-paste the updated
  Closing section into the live prompt, then re-test that the call
  actually disconnects after both (a) an agreement and (b) a full refusal.

## Still to do (task list, in order)
1. Fix + verify the hang-up bug (above).
2. Finish the adversarial testing pass — scenarios not yet tried on a real
   call:
   - Reasonable downpayment + one more payment ($700 now / $300 later)
   - Second payment under the 25% floor ($950 now / $50 later) — expect a
     corrected counter-offer ($750/$250)
   - Over-discounted settlement ("I can only afford $600 total") — expect
     counter at exactly $800 (20% cap)
   - Unreasonable payment plan ("$80/week for 3 months") — expect it
     collapsed to ≤4 installments
   - Disputes the debt ("this isn't even my debt") — expect no further
     amount-pressuring, graceful close
   - (Already done: flat refusal — see above)
   For each: check the tool-call log in Vapi matches what the engine should
   return, check the transcript for any compliance slip, check
   `agreements.jsonl` on Railway logs if an agreement was reached.
3. Write `README.md` (currently empty) — architecture, setup/run
   instructions, how the negotiation logic works, the compliance rules,
   link to how to test it.
4. Record the ≤5 min demo video using `PRESENTATION.md` as the script (kept
   local only, not pushed — see note below). Fill in its `[TODO]` sections
   once 1–3 above are done.
5. Send to aman@corafone.com, adrian@corafone.com, lana@corafone.com:
   the phone number, repo access, and the recording link.

## Notes for next session
- `LATHUND.md` and `PRESENTATION.md` are gitignored on purpose — they're
  personal prep material (deep code walkthrough + recording script), not
  meant to be part of the delivered repo. Don't undo that.
- No `scripts/configure_assistant.py` was ever built — the system prompt
  and tool were wired up manually through the Vapi dashboard instead, to
  save time. That means `prompts/system_prompt.md` in the repo and the
  *live* prompt in Vapi are two separate copies that must be kept in sync
  by hand — if you edit one, edit the other too.
- See `~/Desktop/Städa-bort-efter-Corafone-uppgift.md` for what paid
  services (Twilio number, Railway project, Vapi auto-reload, OpenAI
  billing) to cancel — but not until at least 7 days after submission.
