"""Create (or promote) an admin user.

Usage:  uv run python -m app.scripts.create_admin admin@example.com "Admin Name"
The password is prompted for interactively so it never lands in shell history.
"""

import asyncio
import getpass
import sys

from pydantic import ValidationError

from app.db import mongo
from app.models.user import RegisterRequest
from app.services.auth_service import EmailTakenError, register_user


async def main(email: str, full_name: str) -> None:
    await mongo.connect()
    try:
        existing = await mongo.get_db().users.find_one({"email": email.strip().lower()})
        if existing:
            await mongo.get_db().users.update_one(
                {"_id": existing["_id"]}, {"$set": {"role": "admin"}}
            )
            print(f"Promoted existing user {existing['email']} to admin.")
            return
        password = getpass.getpass("Admin password: ")
        if password != getpass.getpass("Confirm password: "):
            sys.exit("Passwords do not match.")
        try:
            data = RegisterRequest(email=email, password=password, full_name=full_name)
        except ValidationError as e:
            sys.exit(f"Invalid input: {e.errors()[0]['msg']}")
        try:
            user = await register_user(data, role="admin")
        except EmailTakenError:
            sys.exit("Email already registered.")
        print(f"Created admin {user['email']}.")
    finally:
        await mongo.close()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1], sys.argv[2]))
