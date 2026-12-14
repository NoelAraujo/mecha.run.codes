from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncio
    import logging

    from ...model import Commit, TestCase, TestCaseResult


class DataProvider:
    """Abstract interface for data providers.

    Implementations access the database asynchronously and hold a connection
    pool that must be opened before use (and closed on shutdown).
    """

    async def open(self) -> None:
        """Open any underlying resources (e.g. a connection pool)."""

    async def close(self) -> None:
        """Close any underlying resources (e.g. a connection pool)."""

    async def listen_for_commits(
        self, _wake_event: asyncio.Event, _logger: logging.Logger
    ) -> None:
        """Optional push notification listener to wake the poller immediately."""
        return

    async def fetch_commits_in_queue(self) -> list[Commit]:
        raise NotImplementedError()

    async def update_commit(self, _commit: Commit) -> None:
        raise NotImplementedError()

    async def store_commit_test_results(
        self, _commit: Commit, _test_results: list[TestCaseResult]
    ) -> None:
        raise NotImplementedError()

    async def publish_results(
        self, commit: Commit, test_results: list[TestCaseResult]
    ) -> None:
        await self.store_commit_test_results(commit, test_results)
        await self.update_commit(commit)

    async def delete_commit_test_results(self, _commit: Commit) -> None:
        raise NotImplementedError()

    async def fetch_exercise_files(self, _commit: Commit) -> list[str]:
        raise NotImplementedError()

    async def fetch_zip_profile(
        self, _commit: Commit
    ) -> tuple[str | None, str | None, str | None]:
        """Resolved language, entry point and image for a project ZIP."""
        return None, None, None

    async def pin_zip_image(self, _commit: Commit, _reference: str) -> None:
        """Persist the first resolved image before a ZIP project runs."""

    async def fetch_test_cases(self, _commit: Commit) -> list[TestCase]:
        raise NotImplementedError()

    async def claim_commit(self, _commit: Commit) -> bool:
        """Atomically take an ``STATUS_IN_QUEUE`` commit for processing.

        Return ``True`` if this caller won the commit, ``False`` if another
        consumer had already taken it. The default implementation always
        claims: providers without real locking semantics (such as test
        doubles) never reject a commit.
        """
        return True

    async def release_commit(self, _commit: Commit) -> None:
        """Return a claimed commit to the queue after a retryable failure.

        Only the consumer that holds the claim may call this. The default is a
        no-op for providers without locking semantics.
        """
