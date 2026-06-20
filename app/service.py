from __future__ import annotations

import sqlite3
import uuid
from dataclasses import asdict
from datetime import datetime
from typing import Any

from .rules import RuleError, RulesEngine


class LoyaltyError(Exception):
    status_code = 400


class NotFoundError(LoyaltyError):
    status_code = 404


class ConflictError(LoyaltyError):
    status_code = 409


class InsufficientBalanceError(LoyaltyError):
    status_code = 400


def parse_timestamp(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise LoyaltyError("timestamp must be ISO 8601, e.g. 2026-06-20T10:30:00Z") from exc


class LoyaltyService:
    def __init__(self, conn: sqlite3.Connection, rules_engine: RulesEngine | None = None) -> None:
        self.conn = conn
        self.rules_engine = rules_engine or RulesEngine()

    def ingest_event(
        self,
        *,
        event_id: str,
        user_id: str,
        event_type: str,
        amount: float,
        timestamp: str,
    ) -> dict[str, Any]:
        with self.conn:
            existing = self.conn.execute(
                "SELECT * FROM processed_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            if existing:
                return {
                    "processed": False,
                    "reason": "event_already_processed",
                    "event_id": existing["event_id"],
                    "user_id": existing["user_id"],
                    "points_awarded": existing["points_awarded"],
                    "balance": self.get_balance(existing["user_id"]),
                }

            occurred_at = parse_timestamp(timestamp)
            try:
                rule_result = self.rules_engine.calculate(event_type, amount, occurred_at)
            except RuleError as exc:
                raise LoyaltyError(str(exc)) from exc

            self.conn.execute(
                """
                INSERT INTO processed_events
                    (event_id, user_id, event_type, amount, occurred_at, points_awarded)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_id, user_id, event_type, amount, timestamp, rule_result.points),
            )
            if rule_result.points:
                self.conn.execute(
                    """
                    INSERT INTO ledger_entries
                        (user_id, entry_type, points, source_event_id, description)
                    VALUES (?, 'credit', ?, ?, ?)
                    """,
                    (
                        user_id,
                        rule_result.points,
                        event_id,
                        f"Points earned from {event_type} event {event_id}",
                    ),
                )

        return {
            "processed": True,
            "event_id": event_id,
            "user_id": user_id,
            "points_awarded": rule_result.points,
            "rule_result": asdict(rule_result),
            "balance": self.get_balance(user_id),
        }

    def redeem(
        self,
        *,
        user_id: str,
        reward_id: str,
        redemption_id: str | None = None,
    ) -> dict[str, Any]:
        rewards = self.rules_engine.config["rewards"]
        if reward_id not in rewards:
            raise NotFoundError(f"Unknown reward_id: {reward_id}")

        redemption_id = redemption_id or str(uuid.uuid4())
        reward = rewards[reward_id]
        cost = int(reward["cost"])

        with self.conn:
            existing = self.conn.execute(
                "SELECT * FROM redemptions WHERE redemption_id = ?",
                (redemption_id,),
            ).fetchone()
            if existing:
                return {
                    "processed": False,
                    "reason": "redemption_already_processed",
                    "redemption_id": redemption_id,
                    "user_id": existing["user_id"],
                    "reward_id": existing["reward_id"],
                    "points_spent": existing["points_spent"],
                    "balance": self.get_balance(existing["user_id"]),
                }

            balance = self.get_balance(user_id)
            if balance < cost:
                raise InsufficientBalanceError(
                    f"Insufficient balance: reward costs {cost}, current balance is {balance}"
                )

            self.conn.execute(
                """
                INSERT INTO redemptions (redemption_id, user_id, reward_id, points_spent)
                VALUES (?, ?, ?, ?)
                """,
                (redemption_id, user_id, reward_id, cost),
            )
            self.conn.execute(
                """
                INSERT INTO ledger_entries
                    (user_id, entry_type, points, redemption_id, description)
                VALUES (?, 'debit', ?, ?, ?)
                """,
                (user_id, -cost, redemption_id, f"Redeemed {reward['name']}"),
            )

        return {
            "processed": True,
            "redemption_id": redemption_id,
            "user_id": user_id,
            "reward_id": reward_id,
            "points_spent": cost,
            "balance": self.get_balance(user_id),
        }

    def reverse_event(self, event_id: str) -> dict[str, Any]:
        with self.conn:
            event = self.conn.execute(
                "SELECT * FROM processed_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            if not event:
                raise NotFoundError(f"Event not found: {event_id}")

            existing_reversal = self.conn.execute(
                "SELECT * FROM ledger_entries WHERE reverses_event_id = ?",
                (event_id,),
            ).fetchone()
            if existing_reversal:
                raise ConflictError(f"Event already reversed: {event_id}")

            reversal_points = -int(event["points_awarded"])
            self.conn.execute(
                """
                INSERT INTO ledger_entries
                    (user_id, entry_type, points, reverses_event_id, description)
                VALUES (?, 'reversal', ?, ?, ?)
                """,
                (
                    event["user_id"],
                    reversal_points,
                    event_id,
                    f"Reversal for event {event_id}",
                ),
            )

        return {
            "processed": True,
            "event_id": event_id,
            "user_id": event["user_id"],
            "points_reversed": reversal_points,
            "balance": self.get_balance(event["user_id"]),
        }

    def get_balance(self, user_id: str) -> int:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(points), 0) AS balance FROM ledger_entries WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return int(row["balance"])

    def get_ledger(self, user_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT id, user_id, entry_type, points, source_event_id, redemption_id,
                   reverses_event_id, description, created_at
            FROM ledger_entries
            WHERE user_id = ?
            ORDER BY id ASC
            """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def list_rewards(self) -> dict[str, Any]:
        return self.rules_engine.config["rewards"]
