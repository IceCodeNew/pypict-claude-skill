#!/usr/bin/env python3
"""
PICT Helper Script

Utilities for working with PICT (Pairwise Independent Combinatorial Testing)
models and test cases:

  generate  Build a PICT model text from a JSON config (with weights, negatives,
            parameter reuse, and sub-models).
  format    Render PICT tool output (TSV) as a Markdown table.
  parse     Parse PICT tool output (TSV) into JSON.
  run       Execute PICT to generate test cases (via pypict or the `pict` CLI).
  validate  Sanity-check a model file (undefined parameter references, etc.).

Requirements:
    Python 3.11+
    Optional: `pip install pypict` to run PICT in-process, or install the
    `pict` command-line tool separately.

Usage:
    python pict_helper.py generate config.json
    python pict_helper.py format output.txt
    python pict_helper.py parse output.txt
    python pict_helper.py run model.txt
    python pict_helper.py validate model.txt
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, Iterable, List, Sequence, Tuple

DEFAULT_ORDER = 2


class PictHelperError(Exception):
    """Raised for user-facing errors in this helper script."""


# ── config → model text ──────────────────────────────────────────────────────


def _format_value(value: Any) -> str:
    """Format a single parameter value, supporting optional weights.

    A value may be a plain string, e.g. ``"Chrome"``, or a mapping with a
    ``value`` key and optional positive ``weight``, e.g.
    ``{"value": "Primary", "weight": 10}``.
    """
    if isinstance(value, dict):
        if "value" not in value:
            raise PictHelperError(
                f"value entry must contain a 'value' key, got {value!r}"
            )
        name = str(value["value"])
        weight = value.get("weight")
        if weight is not None:
            if not isinstance(weight, int) or isinstance(weight, bool) or weight < 1:
                raise PictHelperError(
                    f"weight for {name!r} must be a positive integer, got {weight!r}"
                )
            return f"{name} ({weight})"
        return name
    return str(value)


def generate_model(config: Dict[str, Any]) -> str:
    """Generate a PICT model string from a parsed JSON config.

    Example config::

        {
            "parameters": {
                "Browser": ["Chrome", "Firefox", "Safari"],
                "OS": ["Windows", "MacOS", "Linux"],
                "Memory": ["4GB", "8GB", "16GB"]
            },
            "constraints": [
                "IF [OS] = \"MacOS\" THEN [Browser] <> \"IE\"",
                "IF [Memory] = \"4GB\" THEN [OS] <> \"MacOS\""
            ],
            "submodels": [
                {"parameters": ["OS", "Memory"], "order": 2}
            ]
        }
    """
    if not isinstance(config, dict):
        raise PictHelperError(
            f"config must be a JSON object, got {type(config).__name__}"
        )
    parameters = config.get("parameters", {})
    if not isinstance(parameters, dict) or not parameters:
        raise PictHelperError("config must define a non-empty 'parameters' object")

    constraints = config.get("constraints", [])
    submodels = config.get("submodels", [])
    if not isinstance(constraints, list):
        raise PictHelperError("config 'constraints' must be a list")
    if not isinstance(submodels, list):
        raise PictHelperError("config 'submodels' must be a list")

    parameter_names: Dict[str, str] = {}
    duplicate_names: List[str] = []
    for name in parameters:
        normalized_name = str(name).casefold()
        if normalized_name in parameter_names:
            duplicate_names.append(f"{parameter_names[normalized_name]!r} / {name!r}")
        else:
            parameter_names[normalized_name] = str(name)
    if duplicate_names:
        raise PictHelperError(
            "parameter names must be unique case-insensitively: "
            + ", ".join(duplicate_names)
        )

    lines: List[str] = ["# Generated PICT Model", ""]

    lines.append("# Parameters")
    for name, values in parameters.items():
        if not isinstance(values, list):
            raise PictHelperError(
                f"values for parameter {name!r} must be a list, got {type(values).__name__}"
            )
        if not values:
            raise PictHelperError(f"parameter {name!r} must have at least one value")
        lines.append(f"{name}: {', '.join(_format_value(v) for v in values)}")

    if submodels:
        lines.append("")
        lines.append("# Sub-models")
        for sm in submodels:
            if not isinstance(sm, dict) or "parameters" not in sm:
                raise PictHelperError(
                    f"each submodel must be an object with a 'parameters' list, got {sm!r}"
                )
            params = sm["parameters"]
            if (
                not isinstance(params, list)
                or not all(isinstance(p, str) for p in params)
                or not params
            ):
                raise PictHelperError(
                    f"submodel 'parameters' must be a non-empty list of strings, got {params!r}"
                )
            order = sm.get("order")
            if order is not None:
                if not isinstance(order, int) or isinstance(order, bool) or order < 1:
                    raise PictHelperError(
                        f"submodel order must be a positive integer, got {order!r}"
                    )
                if order > len(params):
                    raise PictHelperError(
                        f"submodel order {order} exceeds its {len(params)} parameters"
                    )
            unknown_params = [
                param for param in params if param.casefold() not in parameter_names
            ]
            if unknown_params:
                raise PictHelperError(
                    "submodel references unknown parameters: "
                    + ", ".join(unknown_params)
                )
            if order is not None:
                lines.append("{" + ", ".join(params) + f"}} @ {order}")
            elif len(params) == 1:
                lines.append("{" + ", ".join(params) + "} @ 1")
            else:
                lines.append("{" + ", ".join(params) + "}")

    if constraints:
        lines.append("")
        lines.append("# Constraints")
        for constraint in constraints:
            if not isinstance(constraint, str):
                raise PictHelperError(
                    f"each constraint must be a string, got {type(constraint).__name__}"
                )
            constraint = constraint.strip()
            if not constraint:
                raise PictHelperError("constraints must not be empty strings")
            if not constraint.endswith(";"):
                constraint += ";"
            lines.append(constraint)

    return "\n".join(lines)


# ── TSV helpers ──────────────────────────────────────────────────────────────


def _normalize_rows(
    header: Iterable[Any],
    rows: Iterable[Iterable[Any]],
    *,
    row_label: str = "row",
    first_row_number: int = 1,
) -> Tuple[List[str], List[List[str]]]:
    """Convert cells to strings and require rows to match the header width."""
    normalized_header = [str(cell) for cell in header]
    normalized_rows: List[List[str]] = []
    for row_number, row in enumerate(rows, first_row_number):
        normalized_row = [str(cell) for cell in row]
        if len(normalized_row) > len(normalized_header):
            raise PictHelperError(
                f"{row_label} {row_number} has {len(normalized_row)} fields; "
                f"expected {len(normalized_header)}"
            )
        normalized_row.extend([""] * (len(normalized_header) - len(normalized_row)))
        normalized_rows.append(normalized_row)
    return normalized_header, normalized_rows


def _read_tsv(path: str) -> Tuple[List[str], List[List[str]]]:
    """Read a PICT output (TSV) file into (header, rows)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except OSError as e:
        raise PictHelperError(f"Could not read {path}: {e}")

    data = [line.rstrip("\n").split("\t") for line in lines if line.strip()]
    if not data:
        return [], []
    return _normalize_rows(data[0], data[1:], row_label="TSV row", first_row_number=2)


def format_output(output_file: str) -> str:
    """Format PICT tool output as a Markdown table."""
    header, rows = _read_tsv(output_file)
    if not header:
        return "No output to format"

    table: List[str] = []
    table.append("| " + " | ".join(header) + " |")
    table.append("| " + " | ".join("---" for _ in header) + " |")
    for row in rows:
        table.append("| " + " | ".join(row) + " |")
    return "\n".join(table)


def parse_output(output_file: str) -> List[Dict[str, str]]:
    """Parse PICT tool output into a list of per-test-case dictionaries."""
    header, rows = _read_tsv(output_file)
    if not header:
        return []

    test_cases: List[Dict[str, str]] = []
    for idx, row in enumerate(rows, 1):
        test_case: Dict[str, str] = {"test_id": str(idx)}
        for key, value in zip(header, row, strict=True):
            test_case[key] = value
        test_cases.append(test_case)
    return test_cases


# ── running PICT ─────────────────────────────────────────────────────────────


def run_pict(
    model_text: str, order: int = DEFAULT_ORDER
) -> Tuple[List[str], List[List[str]]]:
    """Execute PICT and return (header, rows).

    Tries, in order: the ``pypict`` Python package, then the ``pict`` command-
    line tool. Raises :class:`PictHelperError` if neither is available.
    """
    if not isinstance(order, int) or isinstance(order, bool) or order < 1:
        raise PictHelperError(f"order must be a positive integer, got {order!r}")

    try:
        import pypict.cmd  # type: ignore
    except ImportError:
        pass
    else:
        try:
            header, rows = pypict.cmd.from_model(model_text, order=order)
        except Exception as e:
            raise PictHelperError(f"pypict failed: {e}") from e
        return _normalize_rows(header, rows, row_label="PICT row")

    pict_bin = shutil.which("pict")
    if pict_bin is None:
        raise PictHelperError(
            "Could not run PICT: install pypict (`pip install pypict`) or the "
            "`pict` command-line tool (https://github.com/microsoft/pict)."
        )

    # pict expects a model file path; use a temp file instead of /dev/stdin so
    # the fallback works cross-platform (e.g. Windows pict.exe).
    try:
        fd, model_path = tempfile.mkstemp(suffix=".txt", prefix="pict_model_")
    except OSError as e:
        raise PictHelperError(f"Could not create temporary PICT model: {e}") from e
    try:
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(model_text)
            result = subprocess.run(
                [pict_bin, model_path, f"/o:{order}"],
                capture_output=True,
                text=True,
            )
        except (OSError, subprocess.SubprocessError) as e:
            raise PictHelperError(f"Could not execute `pict`: {e}") from e
    finally:
        try:
            os.remove(model_path)
        except OSError:
            pass

    if result.returncode != 0:
        raise PictHelperError(
            f"`pict` failed (exit {result.returncode}): {result.stderr.strip()}"
        )

    lines = [ln for ln in result.stdout.splitlines() if ln.strip()]
    if not lines:
        return [], []
    return _normalize_rows(
        lines[0].split("\t"),
        [ln.split("\t") for ln in lines[1:]],
        row_label="PICT row",
    )


def render_tsv(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Render (header, rows) as TSV text (the native PICT output format)."""
    out = ["\t".join(header)]
    out.extend("\t".join(row) for row in rows)
    return "\n".join(out)


# ── model validation ─────────────────────────────────────────────────────────


def _extract_parameter_names(model_text: str) -> List[str]:
    """Heuristically extract parameter names from a model.

    A parameter line looks like ``Name: value1, value2`` and may reuse another
    parameter (``Name: <Other>, Extra``). Sub-model (``{ ... }``) and
    constraint (ending in ``;``) lines are ignored here.
    """
    names: List[str] = []
    for raw in model_text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("{") or line.endswith(";"):
            continue
        if ":" not in line:
            continue
        name = line.split(":", 1)[0].strip()
        if name and not name.startswith("<"):
            names.append(name)
    return names


def validate_model(model_text: str) -> List[str]:
    """Return a list of human-readable validation warnings for a model.

    This is a lightweight sanity check (not a full grammar parse). It catches
    the most common mistakes: referencing an undefined parameter in a
    constraint, and defining no parameters.
    """
    problems: List[str] = []
    params = _extract_parameter_names(model_text)
    if not params:
        problems.append("No parameter definitions found.")
        return problems

    # PICT matches parameter names case-insensitively by default (unless /c is
    # used), so compare case-folded names while preserving originals for display.
    params_lower = {p.casefold() for p in params}
    constraint_lines: List[str] = []
    for raw in model_text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("{"):
            continue
        if ":" in line:
            possible_parameter = line.split(":", 1)[0].strip().casefold()
            if possible_parameter in params_lower:
                continue
        constraint_lines.append(line)
    constraint_text = "\n".join(constraint_lines)
    referenced = set(re.findall(r"\[([^\]]+)\]", constraint_text))
    for ref in sorted(referenced):
        if ref.casefold() not in params_lower:
            problems.append(
                f"Constraint references unknown parameter [{ref}] "
                f"(defined: {', '.join(sorted(params))})."
            )
    return problems


# ── CLI ──────────────────────────────────────────────────────────────────────


def _load_config(config_file: str) -> Dict[str, Any]:
    try:
        with open(config_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise PictHelperError(f"Invalid JSON in {config_file}: {e}")
    except OSError as e:
        raise PictHelperError(f"Could not read config {config_file}: {e}")


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        raise PictHelperError(f"Could not read {path}: {e}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pict_helper.py",
        description="Utilities for PICT (Pairwise Independent Combinatorial Testing).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate", help="Generate a PICT model from a JSON config.")
    p_gen.add_argument("config_file", help="Path to JSON config file")

    p_fmt = sub.add_parser(
        "format", help="Format PICT output (TSV) as a Markdown table."
    )
    p_fmt.add_argument("output_file", help="Path to PICT output file")

    p_parse = sub.add_parser("parse", help="Parse PICT output (TSV) into JSON.")
    p_parse.add_argument("output_file", help="Path to PICT output file")

    p_run = sub.add_parser("run", help="Run PICT to generate test cases.")
    p_run.add_argument("model_file", help="Path to PICT model file")
    p_run.add_argument(
        "-o",
        "--order",
        type=int,
        default=DEFAULT_ORDER,
        help="combination order (default: 2)",
    )
    p_run.add_argument(
        "--format",
        choices=["tsv", "markdown", "json"],
        default="tsv",
        help="output format (default: tsv)",
    )

    p_val = sub.add_parser("validate", help="Sanity-check a PICT model file.")
    p_val.add_argument("model_file", help="Path to PICT model file")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "generate":
            print(generate_model(_load_config(args.config_file)))
        elif args.command == "format":
            print(format_output(args.output_file))
        elif args.command == "parse":
            print(json.dumps(parse_output(args.output_file), indent=2))
        elif args.command == "run":
            header, rows = run_pict(_read_text(args.model_file), order=args.order)
            header, rows = _normalize_rows(header, rows, row_label="PICT row")
            if args.format == "json":
                cases = [dict(zip(header, row, strict=True)) for row in rows]
                print(json.dumps(cases, indent=2))
            elif args.format == "markdown":
                lines = ["| " + " | ".join(header) + " |"] if header else []
                if header:
                    lines.append("| " + " | ".join("---" for _ in header) + " |")
                    for row in rows:
                        lines.append("| " + " | ".join(row) + " |")
                print("\n".join(lines))
            else:
                print(render_tsv(header, rows))
        elif args.command == "validate":
            problems = validate_model(_read_text(args.model_file))
            if problems:
                for p in problems:
                    print(f"warning: {p}")
                return 1
            print("OK: model looks valid.")
    except PictHelperError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
