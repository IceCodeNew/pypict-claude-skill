# Scripts

This directory contains helper scripts for working with PICT models and test cases.

## Available Scripts

### pict_helper.py

A Python utility (3.11+) for:
- **generate** — build a PICT model from JSON configuration (supports weights, negatives, parameter reuse, and sub-models)
- **format** — render PICT output (TSV) as a Markdown table
- **parse** — parse PICT output (TSV) into JSON
- **run** — execute PICT to generate test cases (via `pypict` or the `pict` CLI)
- **validate** — sanity-check a model (e.g. undefined parameter references)

**Installation (optional, only needed for `run`):**
```bash
pip install pypict
```

> **Platform note:** `pypict` publishes prebuilt wheels only for Linux x86_64
> (Python 3.7–3.10). With the required Python 3.11+, or on macOS and Windows, it must be
> built from source against the PICT shared library. If a source build is
> inconvenient, install the standalone `pict` CLI instead (see below).

If `pypict` is not installed, `run` falls back to the `pict` command-line tool
([microsoft/pict](https://github.com/microsoft/pict)) if it is on your `PATH`.

**Usage:**

1. **Generate PICT model from config:**
   ```bash
   python pict_helper.py generate config.json > model.txt
   ```

2. **Format PICT output as markdown:**
   ```bash
   python pict_helper.py format output.txt
   ```

3. **Parse PICT output to JSON:**
   ```bash
   python pict_helper.py parse output.txt
   ```

4. **Run PICT and emit test cases** (output: `tsv` (default), `markdown`, or `json`):
   ```bash
   python pict_helper.py run model.txt
   python pict_helper.py run model.txt -o 3 --format markdown
   ```

5. **Validate a model file:**
   ```bash
   python pict_helper.py validate model.txt
   ```

**Example config.json** (values may be plain strings, or objects with a `weight`):
```json
{
    "parameters": {
        "Browser": ["Chrome", "Firefox", "Safari"],
        "OS": ["Windows", "MacOS", "Linux"],
        "Memory": ["4GB", "8GB", "16GB"],
        "Type": [
            {"value": "Primary", "weight": 10},
            "Logical",
            "Single"
        ]
    },
    "submodels": [
        {"parameters": ["OS", "Browser"], "order": 2}
    ],
    "constraints": [
        "IF [OS] = \"MacOS\" THEN [Browser] <> \"IE\"",
        "IF [Memory] = \"4GB\" THEN [OS] <> \"MacOS\""
    ]
}
```

## Future Scripts

We welcome contributions for:
- Test automation generators
- Export to test management tools (JIRA, TestRail)
- Integration with CI/CD pipelines
- Coverage analysis tools
- Constraint validation utilities

## Contributing

Have a useful script to share?

1. Add your script to this directory
2. Update this README with usage instructions
3. Add comments and examples in your script
4. Submit a pull request

See [CONTRIBUTING.md](../CONTRIBUTING.md) for guidelines.

## Dependencies

Current scripts use:
- Python 3.11+
- pypict (optional, for `run` to execute PICT in-process)
- `pict` CLI (optional fallback for `run`)

All dependencies should be clearly documented in each script.
