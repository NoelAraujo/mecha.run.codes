"""Verify compiler-engine reads commit owner via users(id) JOIN and never mutates user_email."""

import unittest

from rcc.provider.data.postgres import Postgres
from rcc.tests.test_postgres_provider import FakeConnection, FakeCursor
from rcc.tests.test_prefetch import make_commit


class UserIdSchemaEngineTests(unittest.IsolatedAsyncioTestCase):
    async def test_fetch_commits_in_queue_joins_users_on_user_id(self) -> None:
        cursor = FakeCursor(result_sets=[[]])
        conn = FakeConnection(cursor)
        provider = Postgres.__new__(Postgres)
        provider._pool = type(
            "Pool",
            (),
            {
                "connection": lambda self: type(
                    "Ctx",
                    (),
                    {
                        "__aenter__": lambda s: _ret(conn),
                        "__aexit__": lambda s, *a: _ret(None),
                    },
                )()
            },
        )()
        provider._lease_seconds = 0

        await provider.fetch_commits_in_queue()
        sql = cursor.executed[0][0]
        self.assertIn("users AS usr", sql)
        self.assertIn("com.user_id = usr.id", sql)

    async def test_update_commit_does_not_overwrite_user_email_column(self) -> None:
        cursor = FakeCursor(result_sets=[[]])
        conn = FakeConnection(cursor)
        provider = Postgres.__new__(Postgres)
        provider._pool = type(
            "Pool",
            (),
            {
                "connection": lambda self: type(
                    "Ctx",
                    (),
                    {
                        "__aenter__": lambda s: _ret(conn),
                        "__aexit__": lambda s, *a: _ret(None),
                    },
                )()
            },
        )()
        provider._lease_seconds = 0

        commit = make_commit()
        await provider.update_commit(commit)
        sql = cursor.executed[0][0]
        self.assertNotIn("user_email", sql)


async def _ret(val):
    return val


if __name__ == "__main__":
    unittest.main()
