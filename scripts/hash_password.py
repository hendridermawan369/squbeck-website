"""Print an ADMIN_PASSWORD_HASH value for the given password (prompted, never echoed).

    python scripts/hash_password.py
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.passwords import hash_password  # noqa: E402

pw = getpass.getpass("New admin password (min 12 chars): ")
if len(pw) < 12:
    raise SystemExit("Use at least 12 characters.")
if pw != getpass.getpass("Repeat: "):
    raise SystemExit("Passwords do not match.")
print(hash_password(pw))
