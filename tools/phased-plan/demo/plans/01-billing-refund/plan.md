# Plan: Billing Refund

- **Created:** `2026-12-23`
- **Base revision per repository:** backend `abc0123`, crm `def0456` (fictional, replace before use)
- **Status:** Example only. Validate real commits and contracts before implementation.
- **Progress:** [progress.md](progress.md)

## 1. Goal, Non-Goals & Invariants
- **Goal:** Allow authorized partial refunds from the CRM.
- **Non-Goals:** Email receipts and full checkout redesign.
- **Invariants:** No duplicate charge reversal. Enforce the remaining refundable amount under concurrency.

## 2. Frozen Contracts
- **Schema / API / Types:** POST /payments/{id}/refunds with amount_minor (positive integer) and Idempotency-Key. ADMIN only. Return 201 with refund_id or replay the recorded response. Reject forbidden access with 403 and conflicting key reuse or excess amount with 409.
- **Key Decisions:** Persist the operation key with the request fingerprint. Reuse it for retries at the provider.

## 3. Cross-Layer Impact
| Layer | Affected? | Summary |
|---|---|---|
| Backend | yes | Refund endpoint |
| Web / CRM | yes | Admin action |
| Mobile | no | Unchanged |
| MCP / CLI | no | Unchanged |

## 4. Phase Index
| Phase | TODO | Prerequisites | Model | Est. Files | Repository |
|---|---|---|---|---|---|
| Phase 01 | [todos/phase-01.md](todos/phase-01.md) | none | `standard` | 2 | `backend` |
| Phase 02 | [todos/phase-02.md](todos/phase-02.md) | Phase 01 | `standard` | 2 | `crm` |

## 5. Risks & Rollback
- **Risk:** A timeout after provider acceptance can cause a second refund.
- **Rollback:** Turn off the CRM action and disable new requests. Preserve keys, reconcile pending operations, and review provider state before rollback.
