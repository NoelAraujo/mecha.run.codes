from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase

from apps.core.reference_preflight import case_configuration


class ReferencePreflightTests(SimpleTestCase):
    def test_reports_only_case_configuration_problems(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            for case_id in (1, 2):
                path = root / str(case_id)
                path.mkdir()
                (path / "in").write_text("sample")
            (root / "1" / "out").write_text("expected")
            cases = [(1, 1), (2, 1), (3, 0)]
            self.assertEqual(
                case_configuration(cases, lambda pk: root / str(pk)),
                [
                    {
                        "case_id": 2,
                        "message": "Saída esperada ausente no armazenamento.",
                    },
                    {"case_id": 3, "message": "Entrada ausente no armazenamento."},
                    {
                        "case_id": 3,
                        "message": "Saída esperada ausente no armazenamento.",
                    },
                    {
                        "case_id": 3,
                        "message": "O limite de tempo do caso deve ser positivo.",
                    },
                ],
            )
