import sqlite3
import unittest

from app.database import init_db
from app.service import InsufficientBalanceError, LoyaltyService


class LoyaltyServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        init_db(self.conn)
        self.service = LoyaltyService(self.conn)

    def test_event_ingestion_is_idempotent(self) -> None:
        payload = {
            "event_id": "evt_duplicate",
            "user_id": "user_1",
            "event_type": "deposit",
            "amount": 250,
            "timestamp": "2026-06-20T10:30:00Z",
        }

        first = self.service.ingest_event(**payload)
        second = self.service.ingest_event(**payload)
        ledger = self.service.get_ledger("user_1")

        self.assertTrue(first["processed"])
        self.assertFalse(second["processed"])
        self.assertEqual(first["points_awarded"], second["points_awarded"])
        self.assertEqual(len(ledger), 1)
        self.assertEqual(self.service.get_balance("user_1"), first["points_awarded"])

    def test_redemption_fails_when_balance_is_insufficient(self) -> None:
        with self.assertRaises(InsufficientBalanceError):
            self.service.redeem(user_id="user_2", reward_id="coffee")

        self.assertEqual(self.service.get_balance("user_2"), 0)
        self.assertEqual(self.service.get_ledger("user_2"), [])


if __name__ == "__main__":
    unittest.main()

