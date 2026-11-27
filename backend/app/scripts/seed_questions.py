"""Load the curated interview questions into MongoDB (idempotent).

    uv run python -m app.scripts.seed_questions
"""

import asyncio

from app.db import mongo
from app.interview import bank


async def main() -> None:
    await mongo.connect()
    try:
        added = await bank.seed(force=True)
        total = await mongo.get_db().question_bank.count_documents({"source": "seed"})
        print(f"Question bank: {added} new, {total} curated questions in total.")
    finally:
        await mongo.close()


if __name__ == "__main__":
    asyncio.run(main())
