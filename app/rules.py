from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


CONFIG_PATH = Path(__file__).with_name("config.json")


class RuleError(ValueError):
    pass


@dataclass(frozen=True)
class RuleResult:
    points: int
    base_points: int
    multiplier_names: list[str]
    cap_applied: bool


def load_config(path: str | Path = CONFIG_PATH) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


class RulesEngine:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or load_config()

    def calculate(self, event_type: str, amount: float, occurred_at: datetime) -> RuleResult:
        rules = self.config["event_rules"]
        if event_type not in rules:
            raise RuleError(f"Unknown event type: {event_type}")

        rule = rules[event_type]
        if amount < 0:
            raise RuleError("Amount or quantity cannot be negative")

        base_points = self._base_points(rule, amount)
        points = float(base_points)
        applied: list[str] = []

        for multiplier in self.config.get("multipliers", []):
            if event_type not in multiplier.get("applies_to", []):
                continue
            if self._matches_multiplier(multiplier, occurred_at):
                points *= float(multiplier["factor"])
                applied.append(multiplier["name"])

        cap = int(rule.get("cap", points))
        final_points = min(int(points), cap)
        return RuleResult(
            points=final_points,
            base_points=base_points,
            multiplier_names=applied,
            cap_applied=final_points < int(points),
        )

    @staticmethod
    def _base_points(rule: dict[str, Any], amount: float) -> int:
        if rule["mode"] == "flat":
            return int(rule["points"])
        if rule["mode"] == "amount":
            unit_amount = float(rule["unit_amount"])
            if unit_amount <= 0:
                raise RuleError("unit_amount must be greater than zero")
            units = int(amount // unit_amount)
            return units * int(rule["points_per_unit"])
        raise RuleError(f"Unsupported rule mode: {rule['mode']}")

    @staticmethod
    def _matches_multiplier(multiplier: dict[str, Any], occurred_at: datetime) -> bool:
        if multiplier["type"] == "weekend":
            return occurred_at.weekday() >= 5
        raise RuleError(f"Unsupported multiplier type: {multiplier['type']}")

