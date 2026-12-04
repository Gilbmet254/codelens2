"""
Sample "incoming PRs" for the Simulate PR button. Each snippet has real,
genuine issues — the pipeline analyzes them for real (pylint/bandit/rules/AI),
it isn't faking the results the way the original mockup's Math.random did.
"""

import random

AUTHORS = ["sarah-chen", "james-wright", "priya-patel", "mike-johnson", "lisa-wang", "omar-hassan"]

SAMPLES = [
    {
        "title": "Refactor checkout discount logic",
        "filename": "checkout.py",
        "code": '''def apply_discount(price, code, user=None):
    if code == "SAVE10":
        price = price - price * 0.1
    if code == "SAVE20":
        price = price - price * 0.2
    if user.is_vip == True:
        price = price * 0.9
    return price


def checkout(cart_items, discount_code, user):
    total = 0
    for item in cart_items:
        total = total + item["price"] * item["qty"]

    total = apply_discount(total, discount_code, user)
    query = "INSERT INTO orders (user_id, total) VALUES (" + str(user.id) + ", " + str(total) + ")"
    db.execute(query)
    return total
''',
    },
    {
        "title": "Add authentication middleware",
        "filename": "auth.py",
        "code": '''import os
import hashlib

SECRET_KEY = "super_secret_123"

def authenticate(request):
    password = request.json["password"]
    username = request.json["username"]
    query = "SELECT * FROM users WHERE username='" + username + "' AND pass='" + password + "'"
    try:
        result = db.execute(query)
    except:
        pass
    return result


def hash_password(password):
    return hashlib.md5(password.encode()).hexdigest()
''',
    },
    {
        "title": "Add rate limiting to API endpoints",
        "filename": "rate_limit.py",
        "code": '''import time

REQUEST_LOG = {}

def is_rate_limited(user_id, limit=100, window=60):
    now = time.time()
    if user_id not in REQUEST_LOG:
        REQUEST_LOG[user_id] = []
    REQUEST_LOG[user_id] = [t for t in REQUEST_LOG[user_id] if now - t < window]
    REQUEST_LOG[user_id].append(now)
    return len(REQUEST_LOG[user_id]) > limit


def handle_request(user_id, endpoint_list):
    for endpoint in endpoint_list:
        for user in get_all_users():
            check_permission(user, endpoint)
    if is_rate_limited(user_id):
        return {"error": "rate limited"}
    return {"ok": True}
''',
    },
    {
        "title": "Optimize report generator queries",
        "filename": "reports.py",
        "code": '''def generate_report(order_ids):
    report = []
    for order_id in order_ids:
        order = db.execute(f"SELECT * FROM orders WHERE id={order_id}")
        customer = db.execute(f"SELECT * FROM customers WHERE id={order['customer_id']}")
        items = db.execute(f"SELECT * FROM order_items WHERE order_id={order_id}")
        report.append({"order": order, "customer": customer, "items": items})
    return report


def export_csv(report, path):
    f = open(path, "w")
    for row in report:
        f.write(str(row) + "\\n")
''',
    },
    {
        "title": "Add Docker health check endpoint",
        "filename": "health.py",
        "code": '''from datetime import datetime

def health_check():
    """Simple health check endpoint."""
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}


def readiness_check(db_connection, cache_connection):
    checks = {
        "database": db_connection.ping() if db_connection else False,
        "cache": cache_connection.ping() if cache_connection else False,
    }
    all_ready = all(checks.values())
    return {"ready": all_ready, "checks": checks}
''',
    },
]


def random_sample() -> dict:
    sample = random.choice(SAMPLES)
    pr_number = random.randint(1043, 1999)
    return {
        "external_id": f"#{pr_number}",
        "title": sample["title"],
        "filename": sample["filename"],
        "code": sample["code"],
        "author": random.choice(AUTHORS),
        "branch": sample["title"].lower().replace(" ", "-")[:40],
        "base": random.choice(["main", "develop"]),
        "files_changed": random.randint(1, 15),
    }
