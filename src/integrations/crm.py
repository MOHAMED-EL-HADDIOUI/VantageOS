"""Mock CRM for the sales vertical."""

from __future__ import annotations

from typing import Any


class MockCRM:
    def __init__(self) -> None:
        self.accounts: dict[str, dict[str, Any]] = {
            "ACC-100": {
                "account_id": "ACC-100",
                "name": "Acme Robotics",
                "industry": "manufacturing",
                "owner": "s.reyes",
                "health": "good",
            }
        }
        self.opportunities: dict[str, dict[str, Any]] = {
            "OPP-55": {
                "opportunity_id": "OPP-55",
                "account_id": "ACC-100",
                "stage": "proposal",
                "amount_usd": 48000,
            }
        }
        self.products: dict[str, dict[str, Any]] = {
            "VANTAGE-PRO": {"sku": "VANTAGE-PRO", "name": "VantageOS Pro", "price_usd": 4900}
        }
        self.notes: list[dict[str, Any]] = []
        self.followups: list[dict[str, Any]] = []

    def account(self, account_id: str = "", name: str = "") -> dict[str, Any]:
        if account_id in self.accounts:
            return dict(self.accounts[account_id])
        for acc in self.accounts.values():
            if name.lower() in acc["name"].lower():
                return dict(acc)
        raise KeyError(f"Unknown account: {account_id or name!r}")

    def opportunity(self, opportunity_id: str) -> dict[str, Any]:
        opp = self.opportunities.get(opportunity_id)
        if opp is None:
            raise KeyError(f"Unknown opportunity: {opportunity_id!r}")
        return dict(opp)

    def account_history(self, account_id: str) -> dict[str, Any]:
        self.account(account_id)
        return {
            "account_id": account_id,
            "opportunities": [
                o for o in self.opportunities.values() if o["account_id"] == account_id
            ],
            "notes": [n for n in self.notes if n["account_id"] == account_id],
        }

    def product(self, sku: str = "", query: str = "") -> dict[str, Any]:
        if sku in self.products:
            return dict(self.products[sku])
        for prod in self.products.values():
            if query.lower() in prod["name"].lower():
                return dict(prod)
        raise KeyError(f"Unknown product: {sku or query!r}")

    def add_note(self, account_id: str, note: str, author: str = "rep") -> dict[str, Any]:
        self.account(account_id)
        record = {"account_id": account_id, "note": note, "author": author}
        self.notes.append(record)
        return dict(record)

    def schedule(self, account_id: str, kind: str, when: str) -> dict[str, Any]:
        self.account(account_id)
        record = {"account_id": account_id, "kind": kind, "when": when, "status": "scheduled"}
        self.followups.append(record)
        return dict(record)
