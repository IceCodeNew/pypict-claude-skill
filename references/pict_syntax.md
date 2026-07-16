# PICT Syntax Reference

A complete reference for the PICT (Pairwise Independent Combinatorial Testing) modeling language, based on the [official Microsoft PICT documentation](https://github.com/microsoft/pict/blob/main/doc/pict.md).

PICT takes a plain-text **model file** describing parameters (and their values) plus optional constraints, and emits a compact set of test cases that cover every pairwise (n-wise) combination of values.

## Table of Contents

- [Command-Line Usage](#command-line-usage)
- [Model File Structure](#model-file-structure)
- [Parameter Definitions](#parameter-definitions)
- [Output Format](#output-format)
- [Constraints](#constraints)
  - [Conditional Constraints](#conditional-constraints)
  - [Unconditional Constraints (Invariants)](#unconditional-constraints-invariants)
- [Types](#types)
- [Case Sensitivity](#case-sensitivity)
- [Advanced Modeling Features](#advanced-modeling-features)
  - [Reusing Parameter Definitions](#reusing-parameter-definitions)
  - [Sub-Models](#sub-models)
  - [Aliasing](#aliasing)
  - [Weighting](#weighting)
  - [Seeding](#seeding)
  - [Negative Testing](#negative-testing)
- [Constraint Grammar](#constraint-grammar)
- [Operators Quick Reference](#operators-quick-reference)
- [Cheat Sheet](#cheat-sheet)

---

## Command-Line Usage

PICT runs as a command-line tool that accepts a model file and prints test cases to standard output.

```
Usage: pict model [options]

Options:
  /o:N|max - Order of combinations (default: 2)
  /d:C     - Separator for values  (default: ,)
  /a:C     - Separator for aliases (default: |)
  /n:C     - Negative value prefix (default: ~)
  /e:file  - File with seeding rows
  /r[:N]   - Randomize generation, N - seed
  /c       - Case-sensitive model evaluation
  /s       - Show model statistics
```

### Common Flags

| Flag | Purpose | Example |
| --- | --- | --- |
| `/o:N` | Combination **order**. `2` = pairwise (default), `3` = all triplets, `max` = exhaustive. | `pict model.txt /o:3` |
| `/r[:N]` | **Randomize** output. `N` is an optional seed to replay a run. | `pict model.txt /r:42` |
| `/e:file` | **Seed** the generation with predefined rows. | `pict model.txt /e:seed.txt` |
| `/c` | Make evaluation **case-sensitive**. | `pict model.txt /c` |
| `/s` | Print model **statistics** only (no test cases). | `pict model.txt /s` |
| `/d:C` | Change the value **separator**. | `pict model.txt /d:;` |
| `/a:C` | Change the **alias** separator. | `pict model.txt /a:~` |
| `/n:C` | Change the **negative** value prefix. | `pict model.txt /n:_` |

> **Tip:** The same model and options always produce the same output. Use `/r` to vary the packing of combinations (a different seed often yields a slightly different total number of test cases, ±5–10%).

---

## Model File Structure

A model is a plain-text file with sections that must appear in this order:

```
parameter definitions
[sub-model definitions]
[constraint definitions]
```

- **Parameter definitions** are required; sub-models and constraints are optional.
- Sections do **not** need special separators.
- **Empty lines** can appear anywhere.
- **Comments** start with `#`.

```
#
# This is a sample model for testing volume creation
#

Type:          Primary, Logical, Single, Span, Stripe, Mirror, RAID-5
Size:          10, 100, 500, 1000, 5000, 10000, 40000
Format method: quick, slow
File system:   FAT, FAT32, NTFS
Cluster size:  512, 1024, 2048, 4096, 8192, 16384, 32768, 65536
Compression:   on, off
```

The default value separator is a comma (`,`); override it with `/d`.

---

## Parameter Definitions

Each parameter is one line, with its values delimited by commas:

```
<ParamName> : <Value1>, <Value2>, <Value3>, ...
```

Rules:

- **Parameter names must be unique** (case-insensitive by default).
- Values are **not** required to be unique.
- A parameter is treated as **numeric** if all of its values can be converted to a number (see [Types](#types)).
- By default PICT produces a **pairwise** (order 2) test suite. Use `/o:N` to raise the order (e.g. `/o:3` covers every triplet), up to `max` for an exhaustive suite. `/o:1` only covers all single values.

---

## Output Format

Test cases are printed to standard output:

- **Line 1** contains the parameter names, separated by tabs.
- Each subsequent line is one test case, with values separated by tabs.

This makes redirection to a file a natural **tab-separated values (TSV)** format, ready to import into spreadsheets or the helper script's `format`/`parse` commands. All errors and warnings go to the standard error stream.

---

## Constraints

Constraints express inherent limitations of the modeled domain so that invalid combinations are eliminated **during** generation (not after), which preserves otherwise-valid value pairs.

```
Type:           Primary, Logical, Single, Span, Stripe, Mirror, RAID-5
Size:           10, 100, 500, 1000, 5000, 10000, 40000
Format method:  quick, slow
File system:    FAT, FAT32, NTFS
Cluster size:   512, 1024, 2048, 4096, 8192, 16384, 32768, 65536
Compression:    on, off

IF [File system] = "FAT"   THEN [Size] <= 4096;
IF [File system] = "FAT32" THEN [Size] <= 32000;
```

### Conditional Constraints

A **term** has the form `[parameter] relation value`. Supported relations:

| Relation | Meaning |
| --- | --- |
| `=` | Equal to |
| `<>` | Not equal to |
| `>` | Greater than |
| `>=` | Greater than or equal to |
| `<` | Less than |
| `<=` | Less than or equal to |
| `LIKE` | Wildcard string match (`*` = any chars, `?` = one char) |

```text
[Size] < 10000
[Compression] = "OFF"
[File system] LIKE "FAT*"
```

**`IN`** matches against a set of values:

```text
IF [Cluster size] IN {512, 1024, 2048} THEN [Compression] = "Off";
IF [File system] IN {"FAT", "FAT32"}   THEN [Compression] = "Off";
```

The `IF`, `THEN`, and `ELSE` clauses can combine multiple terms with `NOT`, `AND`, and `OR`. Parentheses override default precedence:

```text
IF [File system] <> "NTFS" OR
 ( [File system] =  "NTFS" AND [Cluster size] > 4096 )
THEN [Compression] = "Off";
```

Parameters can also be compared to **other parameters**:

```text
IF [LANG_1] = [LANG_2]
THEN [OS_1] <> [OS_2] AND [SKU_1] <> [SKU_2];
```

**Negative-value helpers** (see [Negative Testing](#negative-testing)):

```text
ISNEGATIVE([ParameterName])   # true when the value uses the negative prefix
ISPOSITIVE([ParameterName])   # true when it does not

ISNEGATIVE()   # OR  of ISNEGATIVE over all non-result parameters
ISPOSITIVE()   # AND of ISPOSITIVE over all non-result parameters
```

### Unconditional Constraints (Invariants)

An invariant is an always-valid rule with no `IF`:

```text
# At least one parameter must differ to be a meaningful test case
[OS_1] <> [OS_2] OR [SKU_1] <> [SKU_2] OR [LANG_1] <> [LANG_2];

# All parameters must be different
[OS_1] <> [OS_2] AND [SKU_1] <> [SKU_2] AND [LANG_1] <> [LANG_2];
```

---

## Types

PICT has a simple type system with two types: **string** and **numeric**.

- Types do **not** need to be declared. A parameter is numeric when all of its values convert to a number (integer or float).
- Types only matter when evaluating constraints: a **numeric** parameter is only comparable to a number, and a **string** parameter only to another string.
- If a value has multiple aliases, only the **first** name is used for type detection.

```text
Size:  1, 2, 3, 4, 5
Value: a, b, c, d

IF [Size] > 3 THEN [Value] > "b";
```

---

## Case Sensitivity

By default, PICT evaluates models **case-insensitively**. For example, `IF [OS] = "Win10"` matches both `Win10` and `win10`, and parameters `OS`/`os` would be treated as duplicates. Pass `/c` to make evaluation fully **case-sensitive**.

---

## Advanced Modeling Features

### Reusing Parameter Definitions

Once a parameter is defined, it can be referenced (with optional extra values) when defining another parameter. This reduces duplication and aids maintainability.

```text
#
# Machine 1
#
OS_1:   Win7, Win8, Win10
SKU_1:  Home, Pro
LANG_1: English, Spanish, Chinese

#
# Machine 2
#
OS_2:   <OS_1>
SKU_2:  <SKU_1>
LANG_2: <LANG_1>, Hindi
```

### Sub-Models

Sub-models bundle parameters into groups that get their own combination **order**. This is useful when some parameters should be tested more (or less) thoroughly, or in isolation.

```text
{ <ParamName1>, <ParamName2>, <ParamName3>, ... } @ <Order>
```

A classic use case is separating hardware from software parameters, so fewer costly hardware configurations are produced:

```text
PLATFORM:  x86, x64, arm
CPUS:      1, 2, 4
RAM:       1GB, 4GB, 64GB
HDD:       SCSI, IDE
OS:        Win7, Win8, Win10
Browser:   Edge, Opera, Chrome, Firefox
APP:       Word, Excel, Powerpoint

{ PLATFORM, CPUS, RAM, HDD } @ 2
```

Rules:

1. You may define as many sub-models as you want; a parameter can belong to several. However, the model hierarchy is only **one level deep**.
2. A sub-model's order cannot exceed its number of parameters.
3. If you omit the order, the global `/o` value is used.

### Aliasing

Aliasing gives a single value multiple names. It does **not** change combinatorial complexity; aliases are treated as one entity, and the names are rotated among test cases in the output. The default alias separator is `|` (override with `/a`).

```text
OS_1:   Win2008, Win2012, Win2016
SKU_1:  Professional, Server | Datacenter
```

Notes:

- Only the **first** name counts when evaluating constraints. `[SKU_1] = "Server"` matches, but `[SKU_1] = "Datacenter"` does not.
- Only the first name is used for type detection and for deciding whether a value is "negative".

### Weighting

Weights bias the generator toward certain values **when the choice does not affect coverage**. Weights are positive integers; the default weight is `1`. Weights are opportunistic hints, not guarantees.

```text
#
# Let's focus on primary partitions formatted with NTFS
#

Type:           Primary (10), Logical, Single, Span, Stripe, Mirror, RAID-5
Format method:  quick, slow
File system:    FAT, FAT32, NTFS (10)
```

Because PICT first minimizes the number of test cases, weight magnitudes have no intuitive meaning — e.g. `NTFS (10)` will not appear ten times more often than `FAT`, it is only ten times more likely to be chosen among coverage-neutral options.

### Seeding

Seeding lets you:

1. Force important (e.g. regression-inducing) combinations into the output, or
2. Reuse a previous run's output to minimize changes when a model is edited.

Seed rows live in a separate file referenced with `/e`:

```bash
pict model.txt /e:seedrows.txt
```

The seed file has the same TSV format as PICT output — the first line holds parameter names (matched by name), and each following line is one (complete or partial) row:

```text
Ver      SKU   Lang  Arch
Win7     Pro   EN    x86
Win7           FR    x86
Win10    Pro   EN    x64
```

Matching rules:

1. A seed parameter absent from the model is ignored (whole column dropped).
2. A seed value absent from the model is ignored; the rest of the row is still used (a complete row may become partial).
3. A seed row that violates a current constraint is skipped entirely.

PICT warns on (1) and (2). For predictable seeding, avoid blank parameter/value names, tab characters in names, and non-unique values within a parameter.

### Negative Testing

Negative testing feeds out-of-range values to confirm the system handles errors correctly. To prevent **input masking** (one invalid input hiding another), PICT ensures at most **one** invalid value appears per test case. Mark a value invalid by prefixing it with `~` (override with `/n`).

```text
#
# SumSquareRoots model
#

A: ~-1, 0, 1, 2
B: ~-1, 0, 1, 2
```

PICT guarantees that every pair of valid values is covered, and that any invalid value is paired only with valid values.

Notes:

1. The `~` prefix is **not** part of the value for type detection or constraint evaluation — write `IF [A] = -1 THEN [B] = 0;` — but it **does** appear in the output.
2. For aliased values, only prefixing the **first** name marks the value invalid.

#### Excluding Entire Parameters — The "Dummy Value" Technique

When a failure-inducing value makes other parameters meaningless, exclude them with a dummy value (e.g. `NA`) plus constraints:

```text
OS: Windows, Ubuntu
CPU: Intel, AMD
DBMS: PostgreSQL, MySQL
JavaVersion: 18, 19, 20
DotNetVersion: 4.8, 4.8.1, NA

IF [OS] = "Ubuntu"
  THEN [DotNetVersion] = "NA"
  ELSE [DotNetVersion] <> "NA";
```

This prevents testable pairs from being "wasted" on combinations that will never execute. The trade-off is that constraints grow more complex as more failure-inducing values are added.

---

## Constraint Grammar

```
Constraints   :: =
  Constraint
| Constraint Constraints

Constraint    :: =
  IF Predicate THEN Predicate ELSE Predicate;
| IF Predicate THEN Predicate;
| Predicate;

Predicate     :: =
  Clause
| Clause LogicalOperator Predicate

Clause        :: =
  Term
| ( Predicate )
| NOT Predicate

Term          :: =
  ParameterName Relation Value
| ParameterName LIKE PatternString
| ParameterName NOT LIKE PatternString
| ParameterName IN { ValueSet }
| ParameterName NOT IN { ValueSet }
| ParameterName Relation ParameterName
| ISNEGATIVE ( ParameterName )
| ISPOSITIVE ( ParameterName )
| ISNEGATIVE ( )
| ISPOSITIVE ( )

ValueSet       :: =
  Value
| Value, ValueSet

LogicalOperator ::=
  AND
| OR

Relation      :: =
  =
| <>
| >
| >=
| <
| <=

ParameterName ::= [String]

Value         :: =
  "String"
| Number

String        :: = whatever is typically regarded as a string of characters

Number        :: = whatever is typically regarded as a number

PatternString ::= string with embedded special characters (wildcards):
                  * a series of characters of any length (can be zero)
                  ? any one character
```

---

## Operators Quick Reference

### Relations (in terms)

| Operator | Meaning | Example |
| --- | --- | --- |
| `=` | Equal to | `[OS] = "MacOS"` |
| `<>` | Not equal to | `[Browser] <> "IE"` |
| `>` | Greater than | `[Size] > 1000` |
| `>=` | Greater than or equal to | `[Size] >= 4096` |
| `<` | Less than | `[Latency] < 50` |
| `<=` | Less than or equal to | `[Size] <= 32000` |
| `LIKE` | Wildcard match | `[File system] LIKE "FAT*"` |
| `IN` | Member of set | `[Cluster size] IN {512, 1024, 2048}` |

### Logical operators

| Operator | Meaning |
| --- | --- |
| `AND` | Logical AND |
| `OR` | Logical OR |
| `NOT` | Logical NOT |

### Constraint structure

| Keyword | Purpose |
| --- | --- |
| `IF` ... `THEN` ... `ELSE` | Conditional rule (each clause ends with `;`) |
| `()` | Grouping / precedence override |
| `ISNEGATIVE()` / `ISPOSITIVE()` | Test for invalid/valid values |

---

## Cheat Sheet

```text
# ── Parameters ──────────────────────────────────────────────
ParamName: Value1, Value2, Value3
Numeric: 1, 2, 3, 4, 5
Weighted: A (10), B, C          # weights bias coverage-neutral choices
Aliased: X | Y | Z              # multiple names for one value
Reused:  <OtherParam>, Extra    # inherit another param's values
Negative: ~Bad, Good1, Good2    # ~ marks invalid (one per test case)

# ── Sub-models (own combination order) ──────────────────────
{ Hardware1, Hardware2 } @ 2

# ── Constraints ─────────────────────────────────────────────
# Conditional
IF [OS] = "MacOS" THEN [Browser] <> "IE";
IF [Env] = "Prod" AND [LogLevel] = "Debug" THEN [Approved] = "False";
IF [Role] = "Guest" THEN [Permission] IN {"Read", "None"};

# Parameter-to-parameter comparison
IF [LANG_1] = [LANG_2] THEN [OS_1] <> [OS_2];

# Unconditional invariant
[OS_1] <> [OS_2];

# Wildcards and negatives
IF [File] LIKE "FAT*" THEN [Compression] = "Off";
IF ISNEGATIVE([A]) THEN [B] = 0;
```

```bash
# ── Running PICT ────────────────────────────────────────────
pict model.txt                   # default pairwise suite
pict model.txt /o:3              # 3-way (triplet) coverage
pict model.txt /r                # randomized packing
pict model.txt /r:42             # reproducible randomized run
pict model.txt /e:seed.txt       # seed with predefined rows
pict model.txt /c                # case-sensitive evaluation
pict model.txt /s                # show statistics only
```

## External Resources

- [Official PICT Documentation](https://github.com/microsoft/pict/blob/main/doc/pict.md)
- [pypict Documentation](https://github.com/kmaehashi/pypict)
- [Pairwise Testing Explained](https://www.pairwisetesting.com/)
- [NIST Automated Combinatorial Testing](https://csrc.nist.gov/projects/automated-combinatorial-testing-for-software)
