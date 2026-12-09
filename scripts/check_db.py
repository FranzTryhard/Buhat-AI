"""Smoke test: verify the app can connect to PostgreSQL via SQLAlchemy."""
import os
import sys

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_SRC_DIR = os.path.join(_PROJECT_ROOT, "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from sqlalchemy import text

from devbridge.database import engine


def main() -> None:
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1")).scalar_one()
    assert result == 1, f"Unexpected result: {result}"
    print("Database connection OK (SELECT 1 = 1)")


if __name__ == "__main__":
    main()