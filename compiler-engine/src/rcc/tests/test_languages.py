import unittest

from rcc.languages import is_compilable, language_from_extension, standardize_extension


class TestOctaveLanguage(unittest.TestCase):
    def test_m_extension_selects_octave_runtime(self) -> None:
        language = language_from_extension("solution.m")
        self.assertIsNotNone(language)
        assert language is not None
        self.assertEqual(language.name, "Octave")
        self.assertTrue(language.image.endswith("compiler-images-octave:latest"))
        self.assertEqual(language.container_memory_limit, "1536m")
        self.assertEqual(language.monitor_memory_limit, 0)

    def test_octave_is_interpreted_not_compiled(self) -> None:
        self.assertEqual(standardize_extension("solution.m"), "m")
        self.assertFalse(is_compilable("m"))
