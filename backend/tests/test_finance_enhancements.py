from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

from tests.helpers import API, dec


def test_classification_review_saves_only_approved_metadata(
    client: TestClient, accounts, categories, make_transaction, balance_of
) -> None:
    expense = make_transaction(
        account_id=accounts["salary-M"],
        category_id=categories["Groceries"],
        transaction_type="expense",
        amount="1250.00",
        transaction_date="2026-11-05",
        description="Weekly grocery shop",
    )
    balance_before = balance_of(accounts["salary-M"])
    review = client.get(f"{API}/classifications/suggestions").json()
    row = next(item for item in review["items"] if item["transaction_id"] == expense["id"])
    assert row["suggested_type"] == "need"
    assert row["confidence"] in {"high", "medium", "low"}

    unchanged = client.get(f"{API}/transactions/{expense['id']}").json()["transaction"]
    assert unchanged["expense_type"] is None
    assert unchanged["amount"] == "1250.00"
    assert unchanged["transaction_date"] == "2026-11-05"
    assert unchanged["description"] == "Weekly grocery shop"

    approved = client.post(
        f"{API}/classifications/approve",
        json={"items": [{"transaction_id": expense["id"], "expense_type": "need"}]},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["applied_count"] == 1
    after = client.get(f"{API}/transactions/{expense['id']}").json()["transaction"]
    assert after["expense_type"] == "need"
    assert after["amount"] == unchanged["amount"]
    assert after["transaction_date"] == unchanged["transaction_date"]
    assert after["description"] == unchanged["description"]
    assert balance_of(accounts["salary-M"]) == balance_before


def test_classification_is_manual_for_new_expenses_and_manual_choices_persist(
    client: TestClient, accounts, categories, make_transaction
) -> None:
    expense = make_transaction(
        account_id=accounts["salary-M"],
        category_id=categories["Transport"],
        transaction_type="expense",
        amount="90.00",
        description="Ride",
        expense_type="want",
    )
    assert expense["expense_type"] == "want"

    changed = client.patch(f"{API}/classifications/{expense['id']}", json={"expense_type": "need"})
    assert changed.status_code == 200
    ledger = client.get(f"{API}/ledger", params={"expense_type": "need"}).json()
    assert any(
        row["id"] == expense["id"] and row["expense_type"] == "need" for row in ledger["items"]
    )

    rerun = client.post(f"{API}/classifications/approve-all").json()
    assert rerun["applied_count"] == 0
    persisted = client.get(f"{API}/transactions/{expense['id']}").json()["transaction"]
    assert persisted["expense_type"] == "need"

    income = client.post(
        f"{API}/transactions",
        json={
            "transaction_date": "2026-11-10",
            "transaction_type": "income",
            "amount": "500.00",
            "account_id": str(accounts["salary-M"]),
            "category_id": str(categories["Salary"]),
            "description": "Salary",
            "expense_type": "need",
        },
    )
    assert income.status_code == 422


def test_classification_analytics_use_expenses_and_subtract_refunds(
    client: TestClient, accounts, categories, make_transaction
) -> None:
    grocery = make_transaction(
        account_id=accounts["salary-M"],
        category_id=categories["Groceries"],
        transaction_type="expense",
        amount="1000.00",
        transaction_date="2026-11-05",
        description="Groceries",
        expense_type="need",
    )
    restaurant = make_transaction(
        account_id=accounts["salary-M"],
        category_id=categories["Transport"],
        transaction_type="expense",
        amount="500.00",
        transaction_date="2026-11-12",
        description="Dinner out",
        expense_type="want",
    )
    make_transaction(
        account_id=accounts["salary-M"],
        category_id=categories["Salary"],
        transaction_type="income",
        amount="9000.00",
        description="Income",
        transaction_date="2026-11-15",
    )
    make_transaction(
        account_id=accounts["salary-M"],
        transaction_type="refund",
        amount="100.00",
        description="Grocery refund",
        transaction_date="2026-11-20",
        related_transaction_id=grocery["id"],
    )
    result = client.get(
        f"{API}/classifications/analytics",
        params={"start_date": "2026-11-01", "end_date": "2026-11-30"},
    )
    assert result.status_code == 200, result.text
    totals = result.json()["totals"]
    assert dec(totals["need"]) == Decimal("900.00")
    assert dec(totals["want"]) == Decimal("500.00")
    assert dec(totals["unclassified"]) == Decimal("0.00")
    assert dec(totals["total"]) == Decimal("1400.00")
    assert result.json()["monthly"][0]["month"] == "2026-11-01"
    assert {row["id"] for row in client.get(f"{API}/transactions").json()["items"]} >= {
        grocery["id"],
        restaurant["id"],
    }


def test_savings_withdrawal_updates_goal_progress_only(client: TestClient) -> None:
    before = client.get(f"{API}/reports/monthly", params={"year": 2026, "month": 11}).json()
    goal = client.post(
        f"{API}/goals",
        json={"name": "Emergency", "target_amount": "1000.00", "status": "active"},
    ).json()
    contribution = client.post(
        f"{API}/goals/{goal['id']}/contributions",
        json={"amount": "800.00", "contribution_date": "2026-11-03", "note": "Saved"},
    )
    assert contribution.status_code == 200
    withdrawal = client.post(
        f"{API}/goals/{goal['id']}/withdrawals",
        json={"amount": "250.00", "withdrawal_date": "2026-11-04", "note": "Used"},
    )
    assert withdrawal.status_code == 200, withdrawal.text
    assert dec(withdrawal.json()["current_amount"]) == Decimal("550.00")
    assert dec(withdrawal.json()["withdrawals"][0]["amount"]) == Decimal("250.00")
    too_much = client.post(
        f"{API}/goals/{goal['id']}/withdrawals",
        json={"amount": "600.00", "withdrawal_date": "2026-11-05"},
    )
    assert too_much.status_code == 422
    after = client.get(f"{API}/reports/monthly", params={"year": 2026, "month": 11}).json()
    assert dec(after["income"]) == dec(before["income"])
    assert dec(after["expenses_gross"]) == dec(before["expenses_gross"])


def test_debt_movements_change_balances_not_income_or_expenses(
    client: TestClient, accounts, balance_of
) -> None:
    balance_before = balance_of(accounts["salary-M"])
    created = client.post(
        f"{API}/debts",
        json={
            "title": "Family loan",
            "direction": "borrowed",
            "person_name": "Family",
            "original_amount": "5000.00",
            "start_date": "2026-11-05",
            "account_id": str(accounts["salary-M"]),
        },
    )
    assert created.status_code == 201, created.text
    debt = created.json()
    assert debt["status"] == "active"
    assert dec(debt["outstanding_amount"]) == Decimal("5000.00")
    assert balance_of(accounts["salary-M"]) == balance_before + Decimal("5000.00")

    report = client.get(f"{API}/reports/monthly", params={"year": 2026, "month": 11}).json()
    before_income, before_expense = dec(report["income"]), dec(report["expenses_gross"])
    paid = client.post(
        f"{API}/debts/{debt['id']}/events",
        json={
            "amount": "2000.00",
            "event_date": "2026-11-08",
            "account_id": str(accounts["salary-M"]),
            "description": "Part repayment",
        },
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "partially_paid"
    assert dec(paid.json()["outstanding_amount"]) == Decimal("3000.00")
    assert balance_of(accounts["salary-M"]) == balance_before + Decimal("3000.00")
    after = client.get(f"{API}/reports/monthly", params={"year": 2026, "month": 11}).json()
    assert dec(after["income"]) == before_income
    assert dec(after["expenses_gross"]) == before_expense

    overpay = client.post(
        f"{API}/debts/{debt['id']}/events",
        json={
            "amount": "3001.00",
            "event_date": "2026-11-09",
            "account_id": str(accounts["salary-M"]),
            "description": "Too much",
        },
    )
    assert overpay.status_code == 422


def test_lent_principal_collection_is_not_expense_or_income(
    client: TestClient, accounts, balance_of
) -> None:
    before = balance_of(accounts["salary-M"])
    lent = client.post(
        f"{API}/debts",
        json={
            "title": "Short loan",
            "direction": "lent",
            "person_name": "Friend",
            "original_amount": "1200.00",
            "start_date": "2026-11-10",
            "account_id": str(accounts["salary-M"]),
        },
    )
    assert lent.status_code == 201, lent.text
    debt = lent.json()
    assert balance_of(accounts["salary-M"]) == before - Decimal("1200.00")
    collected = client.post(
        f"{API}/debts/{debt['id']}/events",
        json={
            "amount": "1200.00",
            "event_date": "2026-11-15",
            "account_id": str(accounts["salary-M"]),
            "description": "Full collection",
        },
    )
    assert collected.status_code == 200, collected.text
    assert collected.json()["status"] == "paid"
    assert balance_of(accounts["salary-M"]) == before
    report = client.get(f"{API}/reports/monthly", params={"year": 2026, "month": 11}).json()
    assert dec(report["income"]) == Decimal("0.00")
    assert dec(report["expenses_gross"]) == Decimal("0.00")


def test_notes_crud_and_links_are_independent_of_ledger(
    client: TestClient, accounts, categories, make_transaction, balance_of
) -> None:
    transaction = make_transaction(
        account_id=accounts["salary-M"],
        category_id=categories["Groceries"],
        transaction_type="expense",
        amount="100.00",
        description="Market",
    )
    debt_response = client.post(
        f"{API}/debts",
        json={
            "title": "Shared trip",
            "direction": "lent",
            "person_name": "Friend",
            "original_amount": "50.00",
            "start_date": "2026-11-06",
            "account_id": str(accounts["salary-M"]),
        },
    )
    assert debt_response.status_code == 201, debt_response.text
    debt = debt_response.json()
    balance_before = balance_of(accounts["salary-M"])
    created = client.post(
        f"{API}/notes",
        json={
            "title": "Monthly reminder",
            "content": "Review grocery spending next month.\nKeep the receipt.",
            "label": "Reminder",
            "transaction_id": transaction["id"],
            "debt_id": debt["id"],
        },
    )
    assert created.status_code == 201, created.text
    note = created.json()
    assert note["transaction_description"] == "Market"
    assert note["debt_title"] == "Shared trip"
    assert "Keep the receipt" in note["content"]

    updated = client.patch(f"{API}/notes/{note['id']}", json={"title": "Updated reminder"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated reminder"
    filtered = client.get(f"{API}/notes", params={"label": "Reminder", "search": "grocery"}).json()
    assert filtered["meta"]["total"] == 1
    assert balance_of(accounts["salary-M"]) == balance_before
    assert client.delete(f"{API}/notes/{note['id']}").status_code == 200
