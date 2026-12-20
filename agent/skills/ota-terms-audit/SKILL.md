---
name: ota-terms-audit
description: Audit unstructured Korean and English OTA hotel/flight rate terms, foreign currencies (JPY/USD/EUR), hidden onsite taxes/fees, deposit traps, and personal memory constraints before proposing a switch.
---

# OTA Terms Audit Playbook

Use this playbook whenever evaluating an unstructured hotel/flight offer (Korean, English, or mixed) against an existing booking and the user's personal memory (`/memory/AGENTS.md`).

## 1. Personal Memory First (`/memory/AGENTS.md`)
- Always check the user's natural-language preferences and learned rejection rules in `/memory/AGENTS.md`.
- Only enforce personal deal-breakers that are explicitly listed as concrete rules under `## 거절 이력에서 학습한 개인 금기 사항` in `/memory/AGENTS.md`. If that section has no learned rules yet, do NOT assume extra personal restrictions.
- If a concrete learned rule IS present and the offer clearly violates it, return `SILENCE` and explicitly cite that matching rule from `AGENTS.md`.

## 2. Foreign Currency & Hidden Onsite Fees
- If the offer quotes prices or mandatory onsite fees in foreign currency (`JPY`, `¥`, `USD`, `$`, `EUR`, `€`):
  - Call `convert_currency(amount, currency)` to convert to KRW accurately — never guess exchange rates mentally.
  - Check fee scope carefully:
    - `per person per night` / `1인 1박당` → `amount * guests * nights`
    - `per room per night` / `객실 1박당` → `amount * nights`
    - `per person` / `1인당` → `amount * guests`
    - `per stay` / `예약당` / `숙박 전체` → `amount`
  - Common hidden fees: Japanese accommodation/city tax (숙박세/도시세), hot spring bathing tax (입탕세), resort fee, mandatory facility/cleaning fee.
  - If a mandatory fee is mentioned without a clear numeric rate or scope, return `HOLD`.

## 3. Deposit & Cancellation Traps
- Distinguish **fully refundable security deposit** (affects liquidity/payment limit only, not net cost) from **non-refundable or conditionally deductible deposit** (e.g., "전액 반환 ... 단, 점검 후 일부 차감" → `HOLD`).
- If the headline advertises "Free cancellation / 무료 취소" while fine print says "Non-refundable / 결제 즉시 전액 위약금", always return `HOLD` (conflict takes precedence over `SILENCE`).

## 4. Safe Decision Rule
- `PROPOSE_SWITCH`: All terms clear, personal memory satisfied, net KRW gain (after fees + FX conversion + cancellation penalty) meets user's minimum threshold, and payment limit respected.
- `SILENCE`: Confirmed net loss, gain below user's minimum threshold, or explicit violation of user preference / `AGENTS.md` deal-breaker.
- `HOLD`: Ambiguous fee/tax, currency/amount missing, conflicting refund clauses, or unverifiable deduction exceptions.
