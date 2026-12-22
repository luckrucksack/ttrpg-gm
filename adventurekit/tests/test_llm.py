"""The key seam: the library takes a path, the consumer knows where the key is."""
from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path

from adventurekit import llm


class ApiKeyTests(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in
                       ("OPENROUTER_API_KEY", "ADVENTUREKIT_API_KEY", llm.ENV_FILE_VAR)}
        for name in self._saved:
            os.environ.pop(name, None)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self._restore)

    def _restore(self):
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def _env_file(self, text: str, name: str = "key.env") -> Path:
        path = Path(self.tmp.name) / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_the_environment_wins(self):
        os.environ["OPENROUTER_API_KEY"] = "sk-from-environment"
        os.environ[llm.ENV_FILE_VAR] = str(self._env_file("OPENROUTER_API_KEY=sk-from-file\n"))
        self.assertEqual(llm.api_key(), "sk-from-environment")

    def test_a_named_file_is_read(self):
        path = self._env_file('OPENROUTER_API_KEY="sk-from-file"\n')
        os.environ[llm.ENV_FILE_VAR] = str(path)
        self.assertEqual(llm.api_key(), "sk-from-file")

    def test_several_named_files_are_tried_in_order(self):
        empty = self._env_file("# nothing here\n", name="first.env")
        real = self._env_file("OPENROUTER_API_KEY=sk-second\n", name="second.env")
        os.environ[llm.ENV_FILE_VAR] = os.pathsep.join([str(empty), str(real)])
        self.assertEqual(llm.api_key(), "sk-second")

    def test_no_key_anywhere_is_none_and_the_error_names_the_variable(self):
        os.environ[llm.ENV_FILE_VAR] = str(self._env_file("# nothing\n"))
        self.assertIsNone(llm.api_key())
        with self.assertRaises(llm.LlmError) as caught:
            llm.openrouter("system", "user")
        self.assertIn(llm.ENV_FILE_VAR, str(caught.exception))

    def test_a_named_file_that_cannot_be_read_is_an_error_not_a_missing_key(self):
        path = self._env_file("OPENROUTER_API_KEY=sk-locked\n")
        path.chmod(0o000)
        self.addCleanup(path.chmod, stat.S_IRUSR | stat.S_IWUSR)
        os.environ[llm.ENV_FILE_VAR] = str(path)
        with self.assertRaises(llm.LlmError) as caught:
            llm.api_key()
        self.assertIn("could not be read", str(caught.exception))

    def test_the_library_names_no_profile_or_bot(self):
        source = Path(llm.__file__).read_text(encoding="utf-8")
        for tell in ("profiles/", ".hermes", "extremophilia"):
            self.assertNotIn(tell, source, f"llm.py names {tell!r}; a library names no bot")

    def test_the_doctor_reports_where_it_looked(self):
        described = llm.describe()
        self.assertIn("key_files", described)
        self.assertTrue(all(isinstance(p, str) for p in described["key_files"]))


if __name__ == "__main__":
    unittest.main()
