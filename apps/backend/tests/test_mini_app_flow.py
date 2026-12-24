import os
import sys
import unittest

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["ADMIN_TOKEN"] = "test-admin-key"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app, seed


class MiniAppFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        seed()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        Base.metadata.drop_all(bind=engine)

    def test_rates_quote_idempotency_and_status_history(self):
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)

        directions = self.client.get("/api/v1/rates").json()
        codes = {code for item in directions for code in (item["from_code"], item["to_code"])}
        self.assertEqual(codes, {"USD", "RUB", "UZS", "KZT"})
        usd_uzs = next(item for item in directions if item["from_code"] == "USD" and item["to_code"] == "UZS")

        quote = self.client.post("/api/v1/quote", json={"direction_id": usd_uzs["id"], "amount": "100"})
        self.assertEqual(quote.status_code, 200)
        self.assertEqual(quote.json()["receive_amount"], "1258675.00")

        login = self.client.post("/api/v1/auth/telegram", json={"dev_user": {"id": 919191, "first_name": "Test"}})
        self.assertEqual(login.status_code, 200)
        user_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        payload = {"direction_id": usd_uzs["id"], "amount": "100", "idempotency_key": "test-mini-flow-0001"}
        first = self.client.post("/api/v1/exchange-requests", headers=user_headers, json=payload)
        repeated = self.client.post("/api/v1/exchange-requests", headers=user_headers, json=payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["id"], repeated.json()["id"])

        admin_headers = {"Authorization": "Bearer test-admin-key"}
        changed = self.client.patch(f"/api/v1/admin/requests/{first.json()['id']}/status", headers=admin_headers, json={"status": "REVIEWING"})
        self.assertEqual(changed.status_code, 200)
        detail = self.client.get(f"/api/v1/exchange-requests/{first.json()['id']}", headers=user_headers)
        self.assertEqual([event["new_status"] for event in detail.json()["history"]], ["PENDING", "REVIEWING"])


if __name__ == "__main__":
    unittest.main()
