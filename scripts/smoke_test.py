"""Exercise the running three-container stack without removing existing expenses."""

import json
import sys
from decimal import Decimal
from urllib.error import HTTPError
from urllib.request import Request, urlopen


base_url = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")


def request(path, method="GET", data=None, expected=200):
    body = json.dumps(data).encode() if data is not None else None
    req = Request(base_url + path, data=body, method=method,
                  headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=15) as response:
            assert response.status == expected, response.status
            body = response.read()
            return json.loads(body) if body else None
    except HTTPError as error:
        if error.code != expected:
            raise


created = []
try:
    assert request("/api/health") == {"status": "ok"}
    with urlopen(base_url, timeout=15) as response:
        assert b'<div id="root">' in response.read()
    paths = {period: f"/api/expenses/total?period={period}&date=2040-06-13"
             for period in ("week", "month", "year")}
    before = {period: request(path) for period, path in paths.items()}
    # Same week, same month outside that week, and same year outside that month.
    for expense_date, amount in [("2040-06-13", "12.34"),
                                 ("2040-06-30", "2.66"),
                                 ("2040-01-01", "5.00")]:
        item = request("/api/expenses", "POST", {
            "title": "Container smoke test", "category": "Other",
            "description": "Temporary automated check", "amount": amount,
            "occurred_at": expense_date,
        }, expected=201)
        created.append(item["id"])
        assert Decimal(item["amount"]) == Decimal(amount)
        assert item["occurred_at"] == expense_date
    listed = {item["id"] for item in request("/api/expenses")}
    assert set(created) <= listed
    for period, delta, count in [("week", "12.34", 1), ("month", "15.00", 2), ("year", "20.00", 3)]:
        after = request(paths[period])
        assert Decimal(after["total"]) == Decimal(before[period]["total"]) + Decimal(delta), after
        assert after["count"] == before[period]["count"] + count, after
    request("/api/expenses", "POST", {"title": "Invalid"}, expected=422)
finally:
    for expense_id in created:
        request(f"/api/expenses/{expense_id}", "DELETE", expected=204)

remaining = {item["id"] for item in request("/api/expenses")}
assert not set(created) & remaining
for period, path in paths.items():
    assert request(path) == before[period], period
if created:
    request(f"/api/expenses/{created[0]}", "DELETE", expected=404)
print("PASS: frontend, database health, create/list/delete, validation, and week/month/year totals")
