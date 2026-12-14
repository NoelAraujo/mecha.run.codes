"""Poller wakes immediately when a push notification arrives (PostgreSQL LISTEN/NOTIFY)."""

import asyncio
import logging
import time
import unittest

from rcc.config import Config
from rcc.engine.poller import poll_commits
from rcc.model import Commit
from rcc.tests.test_prefetch import make_commit


class FakeProvider:
    def __init__(self, batches: list[list[Commit]]) -> None:
        self._batches = list(batches)
        self.calls = 0
        self.call_times: list[float] = []
        self.on_fetch: asyncio.Event | None = None

    async def fetch_commits_in_queue(self) -> list[Commit]:
        self.calls += 1
        self.call_times.append(time.monotonic())
        if self.on_fetch is not None:
            self.on_fetch.set()
        if self._batches:
            return self._batches.pop(0)
        return []


def _make_commit(commit_id: int) -> Commit:
    commit = make_commit()
    commit.id = commit_id
    return commit


class PollerWakeupTests(unittest.IsolatedAsyncioTestCase):
    async def test_wake_event_interrupts_long_sleep_immediately(self) -> None:
        provider = FakeProvider([[], [_make_commit(42)]])
        queue: asyncio.Queue[Commit | None] = asyncio.Queue()
        wake_event = asyncio.Event()
        cfg = Config({"min_sleep_time": 10.0, "max_sleep_time": 10.0})
        logger = logging.getLogger("test.poller")

        first_done = asyncio.Event()
        provider.on_fetch = first_done

        task = asyncio.create_task(
            poll_commits(provider, queue, cfg, logger, wake_event=wake_event)
        )
        try:
            await asyncio.wait_for(first_done.wait(), timeout=1.0)
            await asyncio.sleep(0.02)
            t0 = time.monotonic()
            wake_event.set()
            commit = await asyncio.wait_for(queue.get(), timeout=0.5)
            elapsed = time.monotonic() - t0
            self.assertIsNotNone(commit)
            assert commit is not None
            self.assertEqual(commit.id, 42)
            self.assertLess(elapsed, 0.4)
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

    async def test_notification_during_fetch_is_not_lost(self) -> None:
        started_fetch = asyncio.Event()
        release_fetch = asyncio.Event()
        wake_event = asyncio.Event()

        class SlowFirstProvider(FakeProvider):
            async def fetch_commits_in_queue(self) -> list[Commit]:
                if self.calls == 0:
                    self.calls += 1
                    started_fetch.set()
                    await release_fetch.wait()
                    return []
                return await super().fetch_commits_in_queue()

        provider = SlowFirstProvider([[_make_commit(77)]])
        queue: asyncio.Queue[Commit | None] = asyncio.Queue()
        cfg = Config({"min_sleep_time": 10.0, "max_sleep_time": 10.0})
        logger = logging.getLogger("test.poller")

        task = asyncio.create_task(
            poll_commits(provider, queue, cfg, logger, wake_event=wake_event)
        )
        try:
            await asyncio.wait_for(started_fetch.wait(), timeout=1.0)
            # Notification arrives while the first query is still in flight.
            wake_event.set()
            release_fetch.set()
            commit = await asyncio.wait_for(queue.get(), timeout=0.5)
            self.assertIsNotNone(commit)
            assert commit is not None
            self.assertEqual(commit.id, 77)
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task


if __name__ == "__main__":
    unittest.main()
