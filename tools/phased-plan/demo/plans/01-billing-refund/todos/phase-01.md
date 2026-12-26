# Phase 01 — Billing Refund (Step 1)

- **Target Repository:** `backend`
- **Prerequisites:** none
- **Recommended Model:** `standard`
- **Objective:** Enforce authorization, retries and available amount on partial refunds.

## Mini-Contract
- Refer to [../plan.md](../plan.md) for full frozen contracts and rollback rules.
- Key types / API paths / invariants for this phase:
  - POST /payments/{id}/refunds with amount_minor (positive integer) and Idempotency-Key. ADMIN only. Return 201 with refund_id or replay the recorded response. Reject forbidden access with 403 and conflicting key reuse or excess amount with 409.

## Exact Files (target 8–15 when appropriate, maximum 20)
- `src/refunds.py`
- `tests/test_refunds.py`

## Atomic Checklist
- [ ] Enforce authorization, retries and available amount on partial refunds.
- [ ] Test authorization, amount limits and concurrent replay
- [ ] Update `../progress.md` Handoff block (Overwrite, <= 8 lines)

## Compile & Runtime Safety Guards
- Keep this phase independently buildable and committable; preserve layer boundaries and idempotency.

## Verification Commands
```bash
# Run from backend
python3 -m pytest tests/test_refunds.py
```
