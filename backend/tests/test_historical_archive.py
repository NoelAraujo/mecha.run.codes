from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management.base import CommandError
from django.test import SimpleTestCase

from apps.core.historical_archive import migrate_archive


class HistoricalArchiveTests(SimpleTestCase):
    def setUp(self):
        self.source = Path(self.enterContext(TemporaryDirectory()))
        self.target = Path(self.enterContext(TemporaryDirectory()))
        self.key = "commits/20/primeira.py"
        source = self.source / self.key
        source.parent.mkdir(parents=True)
        source.write_bytes(b"print(42)\n")

    def test_plans_copies_and_verifies_without_overwriting(self):
        report = migrate_archive(self.source, self.target, [self.key], mode="plan")
        self.assertEqual(report["pending"], 1)
        self.assertFalse((self.target / self.key).exists())
        self.assertEqual(
            migrate_archive(self.source, self.target, [self.key], mode="apply")[
                "copied"
            ],
            1,
        )
        self.assertEqual(
            migrate_archive(self.source, self.target, [self.key], mode="verify")[
                "identical"
            ],
            1,
        )
        self.assertEqual((self.target / self.key).read_bytes(), b"print(42)\n")
        self.assertEqual(
            migrate_archive(self.source, self.target, [self.key], mode="apply")[
                "copied"
            ],
            0,
        )

    def test_reports_conflict_or_missing_reference_before_copying(self):
        target = self.target / self.key
        target.parent.mkdir(parents=True)
        target.write_bytes(b"print(21)\n")
        with self.assertRaisesRegex(CommandError, "Divergência"):
            migrate_archive(self.source, self.target, [self.key], mode="apply")
        self.assertEqual(target.read_bytes(), b"print(21)\n")
        target.unlink()
        with self.assertRaisesRegex(CommandError, "Referência sem arquivo"):
            migrate_archive(self.source, self.target, ["cases/10/in"], mode="apply")
        self.assertFalse(target.exists())

    def test_rejects_symbolic_links(self):
        alias = self.source / "commits" / "alias"
        alias.symlink_to(self.source / self.key)
        with self.assertRaisesRegex(CommandError, "Link simbólico"):
            migrate_archive(self.source, self.target, [], mode="apply")
        self.assertFalse((self.target / self.key).exists())
