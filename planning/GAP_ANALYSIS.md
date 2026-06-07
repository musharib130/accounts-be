# Gap Analysis — Immutable Accounting System Build Plan

## Critical Gaps (Must Fix)

### 1. No Testing Strategy
**Problem**: Zero mention of tests in any phase. For a financial system, testing is not optional.
**Fix**: Add test setup to Phase 1 (pytest, fixtures, test DB). Every subsequent phase must include tests for its endpoints + logic.

### 2. No Rollback / Reversal Mechanism
**Problem**: The design doc says "corrections via reversal + new transaction" but the plan never defines how reversals work. Phase 5 needs a `POST /transactions/{id}/reverse` or similar compensating transaction pattern.
**Fix**: Add reversal endpoint + reversal validation logic to Phase 5.

### 3. No Period Closing / Fiscal Year
**Problem**: Accounting systems must lock periods after close to prevent retroactive changes. No concept of accounting periods, fiscal years, or retained earnings calculation exists in the plan.
**Fix**: Add fiscal year + accounting period management. Period closing locks transactions, calculates retained earnings, and prevents entries in closed periods.

### 4. Dangling Dependency — Seed Admin User in Phase 1
**Problem**: Phase 1 says "seed script for default admin user + account types" but password hashing and user logic don't exist until Phase 2.
**Fix**: Move seed script to Phase 2 (post-auth) or Phase 8 (final polish). Phase 1 should only seed account types (enum data), not users.

### 5. No Exception / Error Handling Framework
**Problem**: No consistent error handling pattern for validation failures, execution errors, or 404s. A financial system needs structured, predictable error responses.
**Fix**: Add custom exception classes, global exception handlers, and structured error response models (RFC 7807 Problem Details) to Phase 1.

### 6. No Journal Entry Concept
**Problem**: The plan creates individual `Transaction` rows without a grouping envelope. Real accounting uses journal entries (a batch of DR/CR lines with a description, reference, date). The `ActionLog` is an audit record, not a journal entry.
**Fix**: Introduce a `JournalEntry` entity that groups one or more `TransactionLine` rows. The `ActionLog` references the journal entry.

## Moderate Gaps

### 7. Missing Data Model Specification
**Problem**: The plan says "all SQLModel models" but doesn't specify fields, types, relationships, constraints, or indexes for any table.
**Fix**: Add a data dictionary to Phase 1 that defines every column, its type, constraints, and relationships.

### 8. No Database Indexing Strategy
**Problem**: Financial reports aggregate millions of rows. Without indexes on `(account_id, timestamp)`, `(action_log_id)`, report queries will be unusably slow.
**Fix**: Specify indexes per table in the data model.

### 9. No Running Balance / Materialized View
**Problem**: Reports like trial balance recompute balances from scratch every time. At scale this is expensive.
**Fix**: Consider materialized views or a `running_balance` field on transactions for efficient reporting.

### 10. No API Versioning Strategy
**Problem**: All endpoints are root-level (`/accounts`, `/actions`). API will evolve, breaking consumers.
**Fix**: Prefix all endpoints with `/v1/`. Plan for future versions.

### 11. Incomplete User Endpoints
**Problem**: Phase 2 only has `GET /users/me` and `GET /users`. Missing: `PATCH /users/{id}` (update profile), `PATCH /users/{id}/password` (change password), `PATCH /users/{id}/deactivate`.
**Fix**: Add full user lifecycle endpoints.

### 12. No Concurrency Model Specification
**Problem**: The design doc mentions "DB transactions (ACID)" but the plan doesn't specify isolation level, pessimistic vs optimistic locking, or how concurrent execution requests are serialized.
**Fix**: Specify `SERIALIZABLE` or `REPEATABLE READ` isolation for execution, row-level locking on action versions during execution.

### 13. Idempotency Key Lifecycle
**Problem**: Idempotency keys are mentioned but not fully specified — how long do they live? What response is returned for a repeated key? Cleanup strategy?
**Fix**: Specify TTL for idempotency keys, response caching, and periodic cleanup.

### 14. No Manual Journal Entry Support
**Problem**: What if a user needs to make a direct adjustment without an Action? There's no way to post a manual journal entry.
**Fix**: Add `POST /journal-entries` (admin-only) for manual corrections.

### 15. No Currency / Precision Handling
**Problem**: No assumption about base currency, decimal precision, or rounding rules. Financial calculations must be exact.
**Fix**: Specify currency field, decimal precision (e.g., DECIMAL(19,4) for amounts, rounded to 2 decimal places for display). Add currency validation.

## Minor Gaps

### 16. No CORS / Middleware Setup
**Problem**: A web API needs CORS, request ID middleware, and possibly rate limiting middleware from the start.
**Fix**: Add to Phase 1 foundation.

### 17. No Health Check Endpoint
**Problem**: No `GET /health` for monitoring/container orchestration.
**Fix**: Add to Phase 1.

### 18. No Logging / Monitoring
**Problem**: Operational logging (not audit logs) is missing. No mention of structured logging, log levels, or metrics.
**Fix**: Add structured logging setup to Phase 1.

### 19. No Environment Management
**Problem**: No mention of dev/prod config separation, `.env` files, or secrets management.
**Fix**: Add to Phase 1 config loader.

### 20. No Data Export
**Problem**: Financial data typically needs CSV/Excel export for reports. Not mentioned.
**Fix**: Add export endpoints (`?format=csv`) to Phase 6.

### 21. No Flat / Hierarchical Account Structure
**Problem**: Chart of accounts is typically hierarchical (parent/child accounts with rollups). The plan treats accounts as flat.
**Fix**: Add optional `parent_id` to Account model for hierarchy support in reporting.

### 22. No Soft-Delete / Archiving
**Problem**: `PATCH /accounts/{id}` says "toggle active/deactivate" but what about actions, users, schedules? No consistent archive pattern.
**Fix**: Standardize on `is_active` / `is_archived` pattern across all entities.

### 23. Phase 1 Scope Too Large
**Problem**: Phase 1 tries to deliver models, migrations, config, repository pattern, AND seed data all at once. This is a large scope for a first increment.
**Fix**: Split Phase 1 into Phase 1a (app skeleton, config, models, migrations, health check) and Phase 1b (repository pattern, base services).

## Summary of Recommended Additions

| # | Add to Phase | Item |
|---|--------------|------|
| 1 | All | Tests for every endpoint + logic |
| 2 | 1 | Error handling framework, structured responses |
| 3 | 1 | CORS, health check, structured logging, config |
| 4 | 1 | API versioning prefix `/v1/` |
| 5 | 1 | Data dictionary with fields, types, indexes |
| 6 | 2 | Full user lifecycle (update, change password, deactivate) |
| 7 | 3 | Account hierarchy (`parent_id`) |
| 8 | 4 | Input validation schemas for action execution |
| 9 | 5 | Rollback / reversal endpoint |
| 10 | 5 | Journal Entry entity (groups transactions) |
| 11 | 5 | Manual journal entry support |
| 12 | 5 | Concurrency/isolation specification |
| 13 | 5 | Idempotency key TTL + lifecycle |
| 14 | 6 | Accounting periods + fiscal year management |
| 15 | 6 | Period closing + retained earnings |
| 16 | 6 | Data export (CSV) for reports |
| 17 | 6 | Running balance / materialized views |
| 18 | 8 | Soft-delete / archive pattern across all entities |

## Revised Dependency Graph

```
Phase 1a ──► Phase 1b ──► Phase 2 ──► Phase 3 ──► Phase 4 ──► Phase 5 ──► Phase 6
(app skel,  (repo pattern,   │                    │            │            │
 config,     error framework) │                    │            │            │
 models,                      │                    │            ├──► Phase 7 ─┘
 migrations)                  │                    │            │
                              ▼                    ▼            └──► Phase 8
                         (seed admin user)   (period close     (archive pattern,
                                               + fiscal yr)     polish, seed data)
```
