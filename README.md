# Loyalty Points Engine

Backend take-home assignment for a configurable loyalty points service. The project uses FastAPI with SQLite and keeps points as an immutable ledger rather than a mutable balance column.

## Features

- Idempotent transaction event ingestion by `event_id`
- Configurable rules in `app/config.json`
- Base points per event type, weekend multiplier, and per-event caps
- Immutable ledger entries for credits, debits, and reversals
- Reward redemption with insufficient-balance protection
- Event reversal through compensating ledger entries
- Focused automated tests for idempotency and insufficient balance

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On macOS/Linux, activate with:

```bash
source .venv/bin/activate
```

## Run Locally

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://127.0.0.1:8000`. FastAPI docs are available at `http://127.0.0.1:8000/docs`.

SQLite data is stored in `loyalty.db` in the project root. Delete that file if you want a fresh local database.

## Run Tests

The included tests use Python's built-in `unittest` module:

```bash
python -m unittest discover
```

## Example API Requests

Health check:

```bash
curl http://127.0.0.1:8000/health
```

List rewards:

```bash
curl http://127.0.0.1:8000/rewards
```

Ingest a deposit event:

```bash
curl -X POST http://127.0.0.1:8000/events ^
  -H "Content-Type: application/json" ^
  -d "{\"event_id\":\"evt_1001\",\"user_id\":\"user_42\",\"event_type\":\"deposit\",\"amount\":250,\"timestamp\":\"2026-06-20T10:30:00Z\"}"
```

Submit the same request again to verify idempotency. The second response returns `processed: false` and does not add another ledger entry.

Check a user's balance:

```bash
curl http://127.0.0.1:8000/users/user_42/balance
```

View ledger entries:

```bash
curl http://127.0.0.1:8000/users/user_42/ledger
```

Redeem points:

```bash
curl -X POST http://127.0.0.1:8000/redemptions ^
  -H "Content-Type: application/json" ^
  -d "{\"user_id\":\"user_42\",\"reward_id\":\"coffee\",\"redemption_id\":\"red_1001\"}"
```

Reverse an earlier event:

```bash
curl -X POST http://127.0.0.1:8000/events/evt_1001/reverse
```

For macOS/Linux shells, replace the Windows line-continuation character `^` with `\`.

## Rules Configuration

Rules live in `app/config.json`:

- `deposit`: 10 points per 100 currency units, capped at 500
- `purchase`: 5 points per 50 currency units, capped at 300
- `referral`: flat 250 points, capped at 250
- `withdrawal`: valid event type worth 0 points
- `weekend_double_points`: 2x multiplier for deposits, purchases, and referrals on Saturdays/Sundays

Caps are applied after multipliers so stacked bonuses cannot award unlimited points.

## Assumptions

- `amount` is treated as currency for deposits and purchases, and as a generic non-negative quantity for other event types.
- A duplicate `event_id` returns the original result instead of failing, because event producers often retry after timeouts.
- Redemptions accept an optional `redemption_id` so clients can make redemption requests idempotent too.
- Reversing an event creates one compensating ledger entry and cannot be repeated for the same event.
- A reversal can make a balance negative if the user has already spent the points from the original event; this preserves the audit trail rather than hiding the liability.
- Balances are always derived from `SUM(points)` over the ledger, not stored separately.

## Design Decisions and AI Write-up

I designed the core behavior around the assignment's correctness concerns: idempotency first, then an auditable ledger, then configurable rules. AI helped me turn those requirements into a compact FastAPI project structure and draft the first version of endpoint names and README examples. I chose SQLite and a small service layer myself because this keeps the system easy to run while still making the business rules testable without HTTP.

The rules engine reads `app/config.json` so event types, base points, multipliers, and caps can change without editing endpoint code. I kept the multiplier model simple, but applied caps after bonuses to avoid runaway awards. The ledger stores every credit, debit, and reversal as an append-only row because that is easier to audit than a mutable balance column; the balance is derived by summing entries.

One AI-style shortcut I deliberately avoided was "reverse by deleting the original row" or updating a user's balance directly. That would make tests pass in a tiny demo, but it would lose history and break the bank-statement model requested in the PDF. I corrected the design to add a compensating reversal entry instead.
