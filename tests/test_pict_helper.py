import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "pict_helper.py"
SPEC = importlib.util.spec_from_file_location("pict_helper", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
pict_helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pict_helper)


class GenerateModelTests(unittest.TestCase):
    def test_generates_weights_submodels_and_constraints(self):
        config = {
            "parameters": {
                "Browser": [{"value": "Chrome", "weight": 3}, "Firefox"],
                "OS": ["Linux", "Windows"],
            },
            "submodels": [{"parameters": ["Browser", "OS"], "order": 2}],
            "constraints": ['IF [OS] = "Linux" THEN [Browser] = "Firefox"'],
        }

        model = pict_helper.generate_model(config)

        self.assertIn("Browser: Chrome (3), Firefox", model)
        self.assertIn("{Browser, OS} @ 2", model)
        self.assertIn('IF [OS] = "Linux" THEN [Browser] = "Firefox";', model)

    def test_rejects_non_object_parameters(self):
        with self.assertRaisesRegex(
            pict_helper.PictHelperError, "non-empty 'parameters' object"
        ):
            pict_helper.generate_model({"parameters": ["Browser"]})

    def test_rejects_parameter_names_that_collide_case_insensitively(self):
        with self.assertRaisesRegex(
            pict_helper.PictHelperError,
            "unique case-insensitively: 'OS' / 'os'",
        ):
            pict_helper.generate_model(
                {"parameters": {"OS": ["Linux"], "os": ["Windows"]}}
            )

    def test_rejects_non_list_sections(self):
        for key in ("constraints", "submodels"):
            with (
                self.subTest(key=key),
                self.assertRaisesRegex(
                    pict_helper.PictHelperError, f"'{key}' must be a list"
                ),
            ):
                pict_helper.generate_model(
                    {"parameters": {"Browser": ["Chrome"]}, key: {}}
                )

    def test_rejects_invalid_parameter_values(self):
        invalid_values = (
            ("not a list", "must be a list"),
            ([], "at least one value"),
            ([{}], "must contain a 'value' key"),
            ([{"value": "Chrome", "weight": 0}], "positive integer"),
            ([{"value": "Chrome", "weight": True}], "positive integer"),
        )
        for values, message in invalid_values:
            with (
                self.subTest(values=values),
                self.assertRaisesRegex(pict_helper.PictHelperError, message),
            ):
                pict_helper.generate_model({"parameters": {"Browser": values}})

    def test_rejects_invalid_submodels_and_constraints(self):
        invalid_sections = (
            ({"submodels": ["Browser"]}, "each submodel"),
            ({"submodels": [{"parameters": []}]}, "non-empty list of strings"),
            (
                {"submodels": [{"parameters": ["Browser"], "order": 0}]},
                "positive integer",
            ),
            ({"constraints": [1]}, "constraint must be a string"),
            ({"constraints": ["  "]}, "must not be empty"),
        )
        for section, message in invalid_sections:
            with (
                self.subTest(section=section),
                self.assertRaisesRegex(pict_helper.PictHelperError, message),
            ):
                pict_helper.generate_model(
                    {"parameters": {"Browser": ["Chrome"]}, **section}
                )

    def test_supports_unweighted_values_and_default_submodel_order(self):
        model = pict_helper.generate_model(
            {
                "parameters": {"Browser": [{"value": "Chrome"}]},
                "submodels": [{"parameters": ["Browser"]}],
                "constraints": ['[Browser] = "Chrome";'],
            }
        )

        self.assertIn("Browser: Chrome", model)
        self.assertIn("{Browser} @ 1", model)
        self.assertIn('[Browser] = "Chrome";', model)

    def test_rejects_unknown_submodel_parameters_and_excessive_order(self):
        invalid_submodels = (
            (
                {"parameters": ["OperatingSystem"]},
                "unknown parameters: OperatingSystem",
            ),
            ({"parameters": ["Browser"], "order": 2}, "exceeds its 1 parameters"),
        )
        for submodel, message in invalid_submodels:
            with (
                self.subTest(submodel=submodel),
                self.assertRaisesRegex(pict_helper.PictHelperError, message),
            ):
                pict_helper.generate_model(
                    {
                        "parameters": {"Browser": ["Chrome"]},
                        "submodels": [submodel],
                    }
                )


class OutputTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

    def write_file(self, name, content):
        path = Path(self.temp_dir.name) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_format_and_parse_tsv(self):
        path = self.write_file("output.tsv", "Browser\tOS\nChrome\tLinux\n")

        self.assertEqual(
            pict_helper.format_output(path),
            "| Browser | OS |\n| --- | --- |\n| Chrome | Linux |",
        )
        self.assertEqual(
            pict_helper.parse_output(path),
            [{"test_id": "1", "Browser": "Chrome", "OS": "Linux"}],
        )

    def test_missing_tsv_is_a_user_facing_error(self):
        with self.assertRaises(pict_helper.PictHelperError):
            pict_helper.parse_output(str(Path(self.temp_dir.name) / "missing.tsv"))

    def test_empty_tsv_has_empty_representations(self):
        path = self.write_file("empty.tsv", "\n")

        self.assertEqual(pict_helper.format_output(path), "No output to format")
        self.assertEqual(pict_helper.parse_output(path), [])

    def test_format_and_parse_pad_short_rows(self):
        path = self.write_file("short.tsv", "A\tB\n1\n")

        self.assertEqual(
            pict_helper.format_output(path),
            "| A | B |\n| --- | --- |\n| 1 |  |",
        )
        self.assertEqual(
            pict_helper.parse_output(path),
            [{"test_id": "1", "A": "1", "B": ""}],
        )

    def test_rejects_tsv_rows_wider_than_header(self):
        path = self.write_file("wide.tsv", "A\tB\n1\t2\t3\n")

        with self.assertRaisesRegex(pict_helper.PictHelperError, "row 2 has 3 fields"):
            pict_helper.parse_output(path)

    def test_render_tsv(self):
        self.assertEqual(
            pict_helper.render_tsv(["Browser", "OS"], [["Chrome", "Linux"]]),
            "Browser\tOS\nChrome\tLinux",
        )


class RunAndValidationTests(unittest.TestCase):
    def test_rejects_invalid_order_before_selecting_backend(self):
        for order in (0, -1, True):
            with (
                self.subTest(order=order),
                self.assertRaisesRegex(
                    pict_helper.PictHelperError, "order must be a positive integer"
                ),
            ):
                pict_helper.run_pict("Browser: Chrome", order=order)

    def test_uses_pypict_backend_when_available(self):
        package = types.ModuleType("pypict")
        command_module = types.ModuleType("pypict.cmd")
        command_module.from_model = mock.Mock(return_value=(["Number"], [[1], [2]]))
        package.cmd = command_module

        with mock.patch.dict(
            sys.modules, {"pypict": package, "pypict.cmd": command_module}
        ):
            header, rows = pict_helper.run_pict("Number: 1, 2", order=1)

        self.assertEqual(header, ["Number"])
        self.assertEqual(rows, [["1"], ["2"]])
        command_module.from_model.assert_called_once_with("Number: 1, 2", order=1)

    def test_pypict_backend_normalizes_rows_and_wraps_errors(self):
        package = types.ModuleType("pypict")
        command_module = types.ModuleType("pypict.cmd")
        package.cmd = command_module

        command_module.from_model = mock.Mock(
            return_value=(["Browser", "OS"], [["Chrome"]])
        )
        with mock.patch.dict(
            sys.modules, {"pypict": package, "pypict.cmd": command_module}
        ):
            self.assertEqual(
                pict_helper.run_pict("Browser: Chrome"),
                (["Browser", "OS"], [["Chrome", ""]]),
            )

        command_module.from_model = mock.Mock(
            return_value=(["Browser"], [["Chrome", "Linux"]])
        )
        with (
            mock.patch.dict(
                sys.modules, {"pypict": package, "pypict.cmd": command_module}
            ),
            self.assertRaisesRegex(
                pict_helper.PictHelperError, "PICT row 1 has 2 fields; expected 1"
            ),
        ):
            pict_helper.run_pict("Browser: Chrome")

        backend_error = RuntimeError("invalid model")
        command_module.from_model = mock.Mock(side_effect=backend_error)
        with (
            mock.patch.dict(
                sys.modules, {"pypict": package, "pypict.cmd": command_module}
            ),
            self.assertRaisesRegex(
                pict_helper.PictHelperError, "pypict failed: invalid model"
            ) as raised,
        ):
            pict_helper.run_pict("Browser: Chrome")
        self.assertIs(raised.exception.__cause__, backend_error)

    def test_uses_pict_cli_fallback_and_removes_temporary_model(self):
        result = types.SimpleNamespace(
            returncode=0, stdout="Browser\tOS\nChrome\tLinux\n", stderr=""
        )
        with (
            mock.patch.object(pict_helper.shutil, "which", return_value="/bin/pict"),
            mock.patch.object(
                pict_helper.subprocess, "run", return_value=result
            ) as run_mock,
        ):
            header, rows = pict_helper.run_pict("Browser: Chrome", order=2)

        self.assertEqual(header, ["Browser", "OS"])
        self.assertEqual(rows, [["Chrome", "Linux"]])
        command = run_mock.call_args.args[0]
        self.assertEqual(command[0], "/bin/pict")
        self.assertEqual(command[2], "/o:2")
        self.assertFalse(Path(command[1]).exists())

    def test_reports_missing_or_failed_pict_cli(self):
        with (
            mock.patch.object(pict_helper.shutil, "which", return_value=None),
            self.assertRaisesRegex(pict_helper.PictHelperError, "install pypict"),
        ):
            pict_helper.run_pict("Browser: Chrome")

    def test_pict_cli_normalizes_rows_and_wraps_execution_errors(self):
        short_result = types.SimpleNamespace(
            returncode=0, stdout="Browser\tOS\nChrome\n", stderr=""
        )
        with (
            mock.patch.object(pict_helper.shutil, "which", return_value="/bin/pict"),
            mock.patch.object(pict_helper.subprocess, "run", return_value=short_result),
        ):
            self.assertEqual(
                pict_helper.run_pict("Browser: Chrome"),
                (["Browser", "OS"], [["Chrome", ""]]),
            )

        execution_error = OSError("permission denied")
        with (
            mock.patch.object(pict_helper.shutil, "which", return_value="/bin/pict"),
            mock.patch.object(
                pict_helper.subprocess, "run", side_effect=execution_error
            ),
            self.assertRaisesRegex(
                pict_helper.PictHelperError,
                "Could not execute `pict`: permission denied",
            ) as raised,
        ):
            pict_helper.run_pict("Browser: Chrome")
        self.assertIs(raised.exception.__cause__, execution_error)

        temporary_file_error = OSError("disk full")
        with (
            mock.patch.object(pict_helper.shutil, "which", return_value="/bin/pict"),
            mock.patch.object(
                pict_helper.tempfile, "mkstemp", side_effect=temporary_file_error
            ),
            self.assertRaisesRegex(
                pict_helper.PictHelperError,
                "Could not create temporary PICT model: disk full",
            ) as raised,
        ):
            pict_helper.run_pict("Browser: Chrome")
        self.assertIs(raised.exception.__cause__, temporary_file_error)

        result = types.SimpleNamespace(returncode=2, stdout="", stderr="bad model")
        with (
            mock.patch.object(pict_helper.shutil, "which", return_value="/bin/pict"),
            mock.patch.object(pict_helper.subprocess, "run", return_value=result),
            self.assertRaisesRegex(pict_helper.PictHelperError, "bad model"),
        ):
            pict_helper.run_pict("Browser: Chrome")

    def test_empty_pict_output_returns_empty_rows(self):
        result = types.SimpleNamespace(returncode=0, stdout="\n", stderr="")
        with (
            mock.patch.object(pict_helper.shutil, "which", return_value="/bin/pict"),
            mock.patch.object(pict_helper.subprocess, "run", return_value=result),
        ):
            self.assertEqual(pict_helper.run_pict("Browser: Chrome"), ([], []))

    def test_validate_is_case_insensitive_and_reports_unknown_parameters(self):
        model = (
            "Browser: Chrome, Firefox\n"
            'IF [browser] = "Chrome" THEN [OperatingSystem] = "Linux";\n'
        )

        self.assertEqual(
            pict_helper.validate_model(model),
            [
                "Constraint references unknown parameter [OperatingSystem] "
                "(defined: Browser)."
            ],
        )

    def test_validate_reports_model_without_parameters(self):
        self.assertEqual(
            pict_helper.validate_model('# comment\nIF [Browser] = "Chrome";'),
            ["No parameter definitions found."],
        )

    def test_validate_ignores_references_in_comments_and_parameter_values(self):
        model = (
            "Browser: Chrome, [literal]\n"
            '# IF [CommentOnly] = "value";\n'
            'IF [Browser] = "Chrome"; # [InlineComment]\n'
        )

        self.assertEqual(pict_helper.validate_model(model), [])

    def test_validate_scans_all_documented_constraint_prefixes(self):
        model = (
            "Browser: Chrome\n"
            'NOT [MissingNot] = "value";\n'
            '([MissingParenthesized] = "value");\n'
            "ISNEGATIVE([MissingNegative]);\n"
            "ISPOSITIVE([MissingPositive]);\n"
        )

        problems = pict_helper.validate_model(model)

        for name in (
            "MissingNot",
            "MissingParenthesized",
            "MissingNegative",
            "MissingPositive",
        ):
            self.assertTrue(any(f"[{name}]" in problem for problem in problems))

    def test_validate_scans_references_across_multiline_constraints(self):
        model = (
            "Browser: Chrome, Firefox\n"
            'IF [MissingOnFirstLine] = "value" OR\n'
            '   [Browser] = "Firefox"\n'
            'THEN [Browser] = "Chrome";\n'
        )

        self.assertEqual(
            pict_helper.validate_model(model),
            [
                "Constraint references unknown parameter [MissingOnFirstLine] "
                "(defined: Browser)."
            ],
        )

    def test_main_renders_json(self):
        with (
            mock.patch.object(
                pict_helper, "_read_text", return_value="Browser: Chrome"
            ),
            mock.patch.object(
                pict_helper,
                "run_pict",
                return_value=(["Browser", "OS"], [["Chrome"]]),
            ),
            mock.patch("builtins.print") as print_mock,
        ):
            exit_code = pict_helper.main(["run", "model.txt", "--format", "json"])

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            json.loads(print_mock.call_args.args[0]),
            [{"Browser": "Chrome", "OS": ""}],
        )

    def test_main_renders_markdown_and_tsv(self):
        for output_format, expected in (
            (
                "markdown",
                "| Browser | OS |\n| --- | --- |\n| Chrome |  |",
            ),
            ("tsv", "Browser\tOS\nChrome\t"),
        ):
            with (
                self.subTest(output_format=output_format),
                mock.patch.object(pict_helper, "_read_text", return_value="model"),
                mock.patch.object(
                    pict_helper,
                    "run_pict",
                    return_value=(["Browser", "OS"], [["Chrome"]]),
                ),
                mock.patch("builtins.print") as print_mock,
            ):
                exit_code = pict_helper.main(
                    ["run", "model.txt", "--format", output_format]
                )

            self.assertEqual(exit_code, 0)
            print_mock.assert_called_once_with(expected)

    def test_main_validate_reports_success_warnings_and_errors(self):
        with (
            mock.patch.object(
                pict_helper, "_read_text", return_value="Browser: Chrome"
            ),
            mock.patch("builtins.print") as print_mock,
        ):
            self.assertEqual(pict_helper.main(["validate", "model.txt"]), 0)
            print_mock.assert_called_once_with("OK: model looks valid.")

        with (
            mock.patch.object(pict_helper, "_read_text", return_value="# empty"),
            mock.patch("builtins.print") as print_mock,
        ):
            self.assertEqual(pict_helper.main(["validate", "model.txt"]), 1)
            print_mock.assert_called_once_with(
                "warning: No parameter definitions found."
            )

        with (
            mock.patch.object(
                pict_helper,
                "_read_text",
                side_effect=pict_helper.PictHelperError("unreadable"),
            ),
            mock.patch("builtins.print") as print_mock,
        ):
            self.assertEqual(pict_helper.main(["validate", "model.txt"]), 1)
            print_mock.assert_called_once_with(
                "error: unreadable", file=pict_helper.sys.stderr
            )


class FileLoadingTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

    def test_load_config_and_text(self):
        path = Path(self.temp_dir.name) / "config.json"
        path.write_text('{"parameters": {"Browser": ["Chrome"]}}', encoding="utf-8")

        self.assertEqual(
            pict_helper._load_config(str(path)),
            {"parameters": {"Browser": ["Chrome"]}},
        )
        self.assertIn("Browser", pict_helper._read_text(str(path)))

    def test_load_config_reports_invalid_or_missing_files(self):
        invalid = Path(self.temp_dir.name) / "invalid.json"
        invalid.write_text("{", encoding="utf-8")

        with self.assertRaisesRegex(pict_helper.PictHelperError, "Invalid JSON"):
            pict_helper._load_config(str(invalid))

        missing = str(Path(self.temp_dir.name) / "missing.json")
        with self.assertRaisesRegex(pict_helper.PictHelperError, "Could not read"):
            pict_helper._load_config(missing)
        with self.assertRaisesRegex(pict_helper.PictHelperError, "Could not read"):
            pict_helper._read_text(missing)


if __name__ == "__main__":
    unittest.main()
