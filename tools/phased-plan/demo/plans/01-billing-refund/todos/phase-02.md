# Phase 02 — Billing Refund (Step 2)

- **Target Repository:** `crm`
- **Prerequisites:** Phase 01
- **Recommended Model:** `standard`
- **Objective:** Offer an ADMIN-only action behind a disabled-by-default flag. Reuse the key on retry.

## Mini-Contract
- Refer to [../plan.md](../plan.md) for full frozen contracts and rollback rules.
- Key types / API paths / invariants for this phase:
  - POST /payments/{id}/refunds with amount_minor (positive integer) and Idempotency-Key. ADMIN only. Return 201 with refund_id or replay the recorded response. Reject forbidden access with 403 and conflicting key reuse or excess amount with 409.

## Exact Files (target 8–15 when appropriate, maximum 20)
- `src/RefundAction.tsx`
- `test/RefundAction.test.tsx`

## Atomic Checklist
- [ ] Offer an ADMIN-only action behind a disabled-by-default flag. Reuse the key on retry.
- [ ] Test disabled state, hidden action, retry key and 409 handling
- [ ] Update `../progress.md` Handoff block (Overwrite, <= 8 lines)

## Compile & Runtime Safety Guards
- Keep this phase independently buildable and committable; preserve layer boundaries and idempotency.

## Verification Commands
```bash
# Run from crm
npm test -- RefundAction
```
