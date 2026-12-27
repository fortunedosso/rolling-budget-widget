"""
SpendTrackerAPI — AWS Lambda Handler (Python 3.12+)

Provides a minimal serverless REST API backed by Amazon DynamoDB for tracking
discretionary purchases across four tiers ($50+, $100+, $500+, $1,000+) over a
rolling 30-day window.

Expected Environment Variables:
    TABLE_NAME (str): DynamoDB table name (defaults to "SpendTracker").
    API_KEY    (str): Shared secret matched against the incoming `x-api-key`
                      header using a timing-safe comparison.

Supported Routes (API Gateway HTTP API v2 payload format):
    GET    /purchases              -> Returns 30-day tier counts and items.
    POST   /purchases              -> Logs a purchase ({ "tier": 100, "note": "" }).
    DELETE /purchases/{timestamp}  -> Deletes a purchase by its Unix timestamp.
"""

import hmac
import json
import os
import time
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Key

# Initialize DynamoDB resource outside the handler so connections are reused
# across warm Lambda invocations.
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ.get("TABLE_NAME", "SpendTracker"))

# Shared secret key loaded from Lambda environment variables (never hardcoded).
EXPECTED_KEY = os.environ.get("API_KEY", "")

# Single-user partition key and rolling lookback window (30 days in seconds).
USER_ID = "me"
THIRTY_DAYS_SECONDS = 30 * 24 * 60 * 60
SIXTY_DAYS_SECONDS = 60 * 24 * 60 * 60
VALID_TIERS = (50, 100, 500, 1000)


class DecimalEncoder(json.JSONEncoder):
    """Converts DynamoDB Decimal numbers into standard JSON ints or floats."""

    def default(self, obj):
        if isinstance(obj, Decimal):
            return int(obj) if obj % 1 == 0 else float(obj)
        return super().default(obj)


def response(status_code, body):
    """Builds a standard API Gateway HTTP API JSON response."""
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, cls=DecimalEncoder),
    }


def is_authorized(event):
    """Checks the incoming `x-api-key` header using a constant-time comparison."""
    # API Gateway HTTP APIs lowercase all incoming header keys.
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    provided_key = headers.get("x-api-key", "")

    if not EXPECTED_KEY:
        return False
    return hmac.compare_digest(provided_key, EXPECTED_KEY)


def lambda_handler(event, context):
    """Main Lambda entry point for API Gateway HTTP API requests."""
    if not is_authorized(event):
        return response(401, {"error": "Unauthorized"})

    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "")

    # GET /purchases — query items from the last 30 days and count per tier.
    if method == "GET" and path == "/purchases":
        cutoff = int(time.time()) - THIRTY_DAYS_SECONDS
        res = table.query(
            KeyConditionExpression=Key("userId").eq(USER_ID)
            & Key("timestamp").gte(cutoff),
            ScanIndexForward=False,  # Newest first
        )
        items = res.get("Items", [])
        counts = {str(t): 0 for t in VALID_TIERS}
        for item in items:
            tier_key = str(int(item["tier"]))
            if tier_key in counts:
                counts[tier_key] += 1
        return response(200, {"counts": counts, "items": items})

    # POST /purchases — validate tier and write a new purchase record.
    if method == "POST" and path == "/purchases":
        try:
            body = json.loads(event.get("body") or "{}")
            tier = int(body.get("tier", 0))
        except (ValueError, TypeError, json.JSONDecodeError):
            return response(400, {"error": "Invalid JSON body or tier value"})

        if tier not in VALID_TIERS:
            return response(400, {"error": "tier must be 50, 100, 500, or 1000"})

        now = int(time.time())
        item = {
            "userId": USER_ID,
            "timestamp": now,
            "tier": tier,
            "note": str(body.get("note") or "").strip(),
            # Optional DynamoDB TTL attribute for automatic cleanup after 60 days.
            "expiresAt": now + SIXTY_DAYS_SECONDS,
        }
        table.put_item(Item=item)
        return response(201, item)

    # DELETE /purchases/{timestamp} — remove a specific entry by sort key.
    if method == "DELETE" and path.startswith("/purchases/"):
        try:
            ts = int(path.split("/")[-1])
        except ValueError:
            return response(400, {"error": "Invalid timestamp"})

        table.delete_item(Key={"userId": USER_ID, "timestamp": ts})
        return response(200, {"deleted": ts})

    return response(404, {"error": "Not found"})
