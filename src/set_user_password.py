import argparse
from getpass import getpass

import psycopg

from src.config import get_settings
from src.security import hash_password


def main():
    parser = argparse.ArgumentParser(description="Set a password for an existing user.")
    parser.add_argument("user_id", help="Existing user ID")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow replacing an existing password",
    )
    args = parser.parse_args()

    settings = get_settings()

    with psycopg.connect(settings.database_url) as conn:
        user = conn.execute(
            "SELECT password_hash FROM users WHERE user_id = %s",
            (args.user_id,),
        ).fetchone()

        if user is None:
            print(f"User '{args.user_id}' does not exist.")
            return

        if user[0] and not args.force:
            print("This user already has a password.")
            print("Use --force only if you intend to replace it.")
            return

        password = getpass("Enter new password: ")
        confirmation = getpass("Confirm new password: ")

        if password != confirmation:
            print("Passwords do not match.")
            return

        try:
            hashed_password = hash_password(password)
        except ValueError as exc:
            print(str(exc))
            return

        conn.execute(
            "UPDATE users SET password_hash = %s WHERE user_id = %s",
            (hashed_password, args.user_id),
        )

    print(f"Password successfully configured for '{args.user_id}'.")


if __name__ == "__main__":
    main()
