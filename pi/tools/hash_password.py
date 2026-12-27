"""Print the Argon2id hash of the admin password, ready to paste into the environment file (decision D21).

Run from pi/ with the service's dependencies installed:  python tools/hash_password.py
Reads the password from stdin when it is not a terminal (CI):  echo "$PASSWORD" | python tools/hash_password.py
The password itself is never printed or stored; only the hash is.
"""

from __future__ import annotations

import getpass
import sys

from argon2 import PasswordHasher

MIN_LENGTH = 12


def main() -> None:
    if sys.stdin.isatty():
        password = getpass.getpass("Admin password: ")
        if getpass.getpass("Again: ") != password:
            sys.exit("The two passwords differ.")
    else:
        password = sys.stdin.readline().rstrip("\n")
    if len(password) < MIN_LENGTH:
        sys.exit(f"Use at least {MIN_LENGTH} characters.")
    # Single quotes: Docker Compose would otherwise read every "$" in the hash as a variable.
    print(f"ADMIN_PASSWORD_HASH='{PasswordHasher().hash(password)}'")


if __name__ == "__main__":
    main()
