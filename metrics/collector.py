"""WSGI collector and local reporting commands for RBLauncher usage statistics."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import sqlite3
from uuid import UUID


def database():
    connection = sqlite3.connect(os.environ.get("RBLAUNCHER_METRICS_DB", "usage.sqlite3"))
    connection.execute("""
        CREATE TABLE IF NOT EXISTS installations (
            id TEXT PRIMARY KEY,
            last_seen TEXT NOT NULL
        )
    """)
    columns = {column[1] for column in connection.execute("PRAGMA table_info(installations)")}
    if "version" in columns:
        with connection:
            connection.execute("ALTER TABLE installations DROP COLUMN version")
    return connection


def application(environ, start_response):
    status = "404 Not Found"
    if environ.get("PATH_INFO") == "/heartbeat":
        status = "405 Method Not Allowed"
        if environ.get("REQUEST_METHOD") == "POST":
            status = "400 Bad Request"
            try:
                length = int(environ.get("CONTENT_LENGTH") or 0)
                if not 0 < length <= 512:
                    raise ValueError("Invalid payload size")
                payload = json.loads(environ["wsgi.input"].read(length))
                if not isinstance(payload, dict) or set(payload) != {"installation_id"}:
                    raise ValueError("Invalid payload")
                if not all(isinstance(value, str) for value in payload.values()):
                    raise ValueError("Invalid field type")
                identifier = UUID(payload["installation_id"])
                if identifier.version != 4:
                    raise ValueError("Invalid identifier or version")
            except (ValueError, AttributeError):
                pass
            else:
                digest = hashlib.sha256(identifier.bytes).hexdigest()
                now = datetime.now(timezone.utc).isoformat()
                with closing(database()) as connection, connection:
                    connection.execute("""
                        INSERT INTO installations VALUES (?, ?)
                        ON CONFLICT(id) DO UPDATE SET
                            last_seen = excluded.last_seen
                        WHERE excluded.last_seen >= installations.last_seen
                    """, (digest, now))
                status = "204 No Content"
    start_response(status, [("Content-Length", "0")])
    return [b""]


def count(days):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with closing(database()) as connection:
        return connection.execute(
            "SELECT COUNT(*) FROM installations WHERE last_seen >= ?", (since,)
        ).fetchone()[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    if args.days <= 0:
        parser.error("--days must be positive")
    print(count(args.days))
