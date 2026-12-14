import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "pandas_clean.py"
spec = importlib.util.spec_from_file_location("pandas_clean", SCRIPT_PATH)
assert spec is not None and spec.loader is not None
pandas_clean = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pandas_clean)


class PandasCleanTests(unittest.TestCase):
    def run_cli(self, *args: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = pandas_clean.main(args)
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_successful_processing_and_default_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "input.csv")
            path.write_text("Name,Empty\nAna,\nAna,\n", encoding="utf-8")
            output = io.StringIO()
            error = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                exit_code = pandas_clean.main([str(path)])
            self.assertEqual(exit_code, pandas_clean.EXIT_SUCCESS)
            self.assertIn("df_shape (2, 2)", output.getvalue())
            self.assertIn("rows_dropped_duplicates 1", output.getvalue())
            self.assertEqual(error.getvalue(), "")

            default_path = Path(directory, "data.csv")
            default_path.write_text("value\n1\n", encoding="utf-8")
            previous_directory = Path.cwd()
            try:
                os.chdir(directory)
                output = io.StringIO()
                error = io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                    code = pandas_clean.main([])
            finally:
                os.chdir(previous_directory)
            self.assertEqual(code, pandas_clean.EXIT_SUCCESS)
            self.assertIn("df_shape (1, 1)", output.getvalue())
            self.assertEqual(error.getvalue(), "")

    def test_missing_file_has_controlled_error_and_nonzero_exit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory, "missing.csv"))
            exit_code, output, error = self.run_cli(missing)
        self.assertEqual(exit_code, pandas_clean.EXIT_INPUT_ERROR)
        self.assertEqual(output, "")
        self.assertIn("Error: Input file was not found.", error)
        self.assertNotIn("Traceback", error)
        self.assertNotIn(missing, error)

    def test_empty_malformed_and_invalid_encoding_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cases = [
                ("empty.csv", b"", "empty or has no readable header"),
                ("malformed.csv", b"a,b\n1,2,3\n", "malformed"),
                ("encoding.csv", b"name\n\xff\n", "not valid UTF-8"),
            ]
            for filename, contents, expected_message in cases:
                with self.subTest(filename=filename):
                    path = Path(directory, filename)
                    path.write_bytes(contents)
                    exit_code, output, error = self.run_cli(str(path))
                    self.assertEqual(exit_code, pandas_clean.EXIT_INPUT_ERROR)
                    self.assertEqual(output, "")
                    self.assertIn(expected_message, error)
                    self.assertNotIn("Traceback", error)

    def test_permission_error_is_controlled(self) -> None:
        with patch.object(pandas_clean.Path, "open", side_effect=PermissionError):
            error = io.StringIO()
            with contextlib.redirect_stderr(error):
                exit_code = pandas_clean.main(["private.csv"])
        self.assertEqual(exit_code, pandas_clean.EXIT_INPUT_ERROR)
        self.assertIn("permissions", error.getvalue())
        self.assertNotIn("Traceback", error.getvalue())

    def test_unexpected_processing_error_has_processing_exit_code(self) -> None:
        with patch.object(pandas_clean, "load_csv", return_value=pandas_clean.pd.DataFrame({"value": [1]})), \
                patch.object(pandas_clean, "clean_and_report", side_effect=ValueError("private details")):
            error = io.StringIO()
            with contextlib.redirect_stderr(error):
                exit_code = pandas_clean.main(["unused.csv"])
        self.assertEqual(exit_code, pandas_clean.EXIT_PROCESSING_ERROR)
        self.assertNotIn("private details", error.getvalue())
        self.assertIn("CSV data could not be processed", error.getvalue())

    def test_cli_exit_codes_for_success_and_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "valid.csv")
            path.write_text("value\n1\n", encoding="utf-8")
            success = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
            missing = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(
                    Path(directory, "missing.csv"))],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(success.returncode, pandas_clean.EXIT_SUCCESS)
        self.assertIn("df_shape", success.stdout)
        self.assertEqual(missing.returncode, pandas_clean.EXIT_INPUT_ERROR)
        self.assertIn("Input file was not found", missing.stderr)
        self.assertNotIn("Traceback", missing.stderr)


if __name__ == "__main__":
    unittest.main()
