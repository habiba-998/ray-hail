"""Create a password hash for [satra_users.<username>] in Streamlit Secrets. Run it yourself; it only prints to the terminal."""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.access import hash_password  # noqa: E402

p = getpass.getpass("Password (min. 10 characters): ")
if len(p) < 10 or p != getpass.getpass("Repeat: "):
    sys.exit("Passwords must match and have at least 10 characters.")
print(hash_password(p))
