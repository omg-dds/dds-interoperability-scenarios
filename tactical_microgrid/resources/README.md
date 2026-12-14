# TMS Generation Resources

This directory contains the Python tools that generate and validate the TMS
models, samples, reports, and static interoperability test suite. The shell
entry point is [`generate_tms_elements.sh`](../../generate_tms_elements.sh) at
the repository root; it is not stored in this directory. Run it from the
repository root to execute these tools in the required order with explicit
paths.

## Resource scripts

- [`tactical_microgrid/resources/create_appendable_types.py`](create_appendable_types.py)
  derives appendable
  IDL and XML models by adding `int32 extraMember` as the final member of each
  extendable struct while preserving structured key types that cannot change.
- [`tactical_microgrid/resources/check_appendable_types.py`](check_appendable_types.py)
  verifies that the IDL
  and XML models contain exactly one final `extraMember` per extendable struct,
  no `extraMember` in preserved key structs, and no other model changes.
- [`tactical_microgrid/resources/generate_data.py`](generate_data.py) generates
  deterministic valid, invalid,
  appendable extended, and appendable original JSON/XML samples. It also writes
  the sample-count report.
- [`tactical_microgrid/resources/check_member_value_coverage.py`](check_member_value_coverage.py)
  validates
  generated sample pairs and member-value coverage, then writes the coverage,
  invalid-sample, and appendable-sample reports.
- [`tactical_microgrid/resources/test_suite_builder.py`](test_suite_builder.py)
  builds the in-memory valid,
  invalid, TypeIdentifier, and appendable test definitions from explicit model,
  sample, QoS, and topic CSV paths. It is imported by the suite generator rather
  than run directly.
- [`tactical_microgrid/resources/generate_test_suite.py`](generate_test_suite.py)
  uses the suite builder to
  serialize the generated definitions into
  `tactical_microgrid/generated/test_suite.py` as `TMS_TestSuite`.

The suite builder imports the shared helpers
[`test_suite_functions.py`](../../test_suite_functions.py) and
[`test_suite_utilities.py`](../../test_suite_utilities.py) from the repository
root.

### Appendable structured-key rule

For every struct member marked as a key, generation recursively examines its
type:

- If the member type is a struct with no internal key members, that entire
  struct contributes to the enclosing key. The struct is preserved and must
  not receive `extraMember`.
- If the member type is a struct that declares internal key members, only those
  members contribute to the enclosing key. The struct may receive
  `extraMember`, and generation recursively examines the types of its internal
  key members.
- Non-structured key-member types do not exclude a struct from extension.

Both appendable-model validation and appendable sample coverage derive the
expected presence or absence of `extraMember` from this rule. The generated
samples set every declared `extraMember` to `1`.

## Data sample generation

[`generate_data.py`](generate_data.py) generates deterministic test data samples for every
MIL-STD-3071 (TMS) DDS topic defined in the topic description CSV file
([mil-std-3071_topics.csv](../spec/2.0.3-prerelease2/mil-std-3071_topics.csv),
`Data Type` column). Valid samples are produced under
`../generated/data/valid_samples`; invalid samples are produced under
`../generated/data/invalid_samples`.

All sample directories and generated reports are ignored by Git. Generate them
locally before creating the test-suite module or running tests. CI regenerates
them on every run and uploads them in the `generated-tms-inputs` artifact.

Appendable compatibility samples are produced separately under
`../generated/data/appendable/extended`. They use the derived model in
`../generated/models/mil-std-3071_data_model_appendable.xml`, contain only valid
samples, and fix every declared `extraMember` to `1`. There is one populated,
non-maximal representative sample per topic. Matching samples generated from
the original model are stored under
`../generated/data/appendable/not_extended`; appendable echo tests
use them to validate the fields retained by the original subscriber. See [the
TMS README](../README.md) for the generation and test commands.

## Checking member/value coverage

Generate the samples and run the coverage checker from the repository root:

```bash
./generate_tms_elements.sh 2.0.3-prerelease2
```

The checker independently enumerates every value required by the rules below
from the DDS model metadata, verifies that the generator represented every
requirement, and then searches the generated JSON files for each expected
value. A requirement omitted by the generator is reported as `MISSING RULE`,
even when all of the generator's own expectations have matching samples. The
checker reads baseline and valid values under
`../generated/data/valid_samples/json/<Topic>/` and range violations under
`../generated/data/invalid_samples/json/<Topic>/`.

It writes the results in two formats:

- `../generated/reports/member_value_coverage.md` for the standalone readable matrix
- `../generated/reports/member_value_coverage.csv` for filtering or spreadsheet analysis; its
  fourth column lists the matching filename or comma-separated filenames

Each matrix row identifies the topic, full member path, rule, expected JSON
value, pass/missing status, and the first sample where the value was found.
Rows follow member declaration order and keep every value for one member
together. Parent containers come before their children. For example, a
sequence-of-struct lists all sequence length cases first, followed by the
element struct's members and their values.

The CSV uses a file-oriented matrix. Its first three columns are
`memberName`, `type`, and `value tested`; every remaining column is a generated
JSON filename. A cell contains `X` when that file tests the row's value and is
empty otherwise. Rows with the same member, type, and tested-value label are
merged, so one row may contain `X` under several files. The `type` column uses
the underlying kind (`string`, `float`, `int`, `sequence`, `struct`, `enum`,
and so on), not a named typedef such as `Identity` or `Point2DSequence`.
Optional members prefix that kind with `[optional]`, such as `[optional] float`.

The command exits with status `0` when every row passes, `1` when coverage is
missing, and `2` when an input file cannot be read.

> **Note:** an older combinatorial generator used to produce the full Cartesian
> product of every enum value × 3 variants per field. For structs with several
> enums and sequences (e.g. `EnergyStartStopState`, `OperatorIntentState`) this
> exploded into tens of thousands of files per topic. A later revision then
> tried a strict one-factor-at-a-time (OFAT) approach that changed exactly one
> member per sample (relative to a full baseline) — correct, but still
> generated one dedicated sample per member per variant, which is more
> samples than necessary for structs with many independent members (e.g.
> `AcLoadSharingRequest` had 63 samples). The generator now uses the
> **rolling / packed OFAT** approach described below instead.

## Generation strategy: rolling / packed one-factor-at-a-time

There is no need to test every combination of every member together — once a
value has been exercised in at least one sample, that is enough coverage for
it. Unlike a strict "one baseline + one isolated change per sample" design,
independent members are allowed to change **together in the same sample**,
as long as every value required by the rules below still appears in some
generated sample somewhere. Concretely, for every struct (recursively):

1. Each member gets its own ordered **value axis**: its default value first,
   then one entry per required rule variant for that member's kind (see
   below) — e.g. a number's axis is `[default, negative, positive]`, an
   optional member's axis is `[set-default, not-set, ...set-variants...]`.
2. Sibling members' axes are walked **in lock-step**: sample *N* takes, for
   each member, the *N*-th entry of its axis; once a member's axis is
   exhausted, it simply keeps its last-reached value in later samples.
   This means several independent members change in the very same sample
   whenever they each still have an untested value waiting.
3. A member that is itself a struct or a sequence-of-structs contributes its
   *own* recursively-built row list as its axis, so nested member coverage
   (e.g. a struct nested inside a sequence element) is folded into the same
   sample set rather than requiring extra dedicated samples.

Total samples per topic = `1 (baseline) + max(number of axis values needed by
any single member, recursively)` — bounded by the *most-varied* member, not
by the sum/product of every member's variants.

### Value/variant rules per member kind

- **Sequences** start with an empty sequence (`[]`). A DDS sequence has no
  minimum bound, so its minimum length is always zero. To test element
  values, the generator uses a short sequence of `3` elements, or the
  sequence's maximum length when that maximum is less than `3`. It creates
  one case for each value required by the element type and puts that same
  value in every position. If the element is a struct, these values include
  the cases needed to test the struct's members recursively. A bounded
  sequence also gets a maximum-length case when that length was not already
  covered. For example, a sequence bounded at `5` uses lengths `0`, `3`, and
  `5`. An invalid element value is handled differently: it is placed only at
  index `0` of the short sequence, while all other elements keep their
  defaults. This keeps each invalid test focused on one bad value.
- **Strings** start with the empty string (`""`). The next case contains a
  short value of up to `3` characters. If the string has a maximum length,
  the generator also creates a value at exactly that length. It skips the
  separate maximum-length case when the short value already reaches the
  maximum. For example, a string bounded at `5` uses lengths `0`, `3`, and
  `5`; an unbounded string uses only lengths `0` and `3`.
- **Enums** use the first enumerator as the baseline and the last enumerator
  as the additional case. If the enum has only one value, there is no
  additional case.
- **Booleans** use `false` as the baseline and `true` as the additional case.
- **Characters** use `A` as the baseline and `Z` as the additional case. A
  fixed-length `char8` array is filled with `A` and has no other generated
  variants.
- **Numbers without a declared range** start at zero. Signed integers also
  test `-7` and `7`, floating-point values test `-1.5` and `1.5`, and unsigned
  values test `7`.
- **Numbers with a declared range** start at zero when zero is valid;
  otherwise they start at the declared lower bound. The generator also tests
  a negative lower bound and a positive upper bound when each is applicable
  and is not already the baseline.
- **Unions** use the first case as the baseline and the last case as the
  additional case. No unions currently exist in the TMS data model, so this
  support has no model-based coverage yet.
- **Structs** apply these rules recursively to every member. The members move
  through their value lists together, so one generated sample may advance
  several members at once. A member with fewer cases keeps its last value
  while other members finish their remaining cases.
- **Optional members** are present with their default value in the baseline.
  The next case omits the member from the JSON/XML. Later cases include the
  member again and test all values required by its type, including nested
  struct or sequence values.
- **Range violations** generate separate invalid samples. For each declared
  `min`, the generator creates a value just below it when that value is
  representable by the member's DDS primitive type. It likewise creates a
  value just above each declared `max` only when representable. For example,
  `uint16 @min(0)` does not produce `-1`, because `-1` is outside `uint16`.
  These samples are stored under the `invalid/` subfolder because they are
  expected to be rejected rather than communicated successfully.

### Worked example: lock-step axis walking (`AcLoadSharingRequest`)

`AcLoadSharingRequest.parameters` has several sibling members with axes of
different lengths:

- `referenceFrequency`/`referenceVoltage` each nest three `ControlCurve`
  members (`minimum`/`nominal`/`maximum`), each with a `points` sequence
  whose axis is `[empty (default), all elements negative, all elements
  positive, max length=21 (all elements default)]` — **4** entries.
- `minRealPower`, `maxRealPower`, `minFrequency`, ... are plain numbers whose
  axis is `[default=0, negative, positive]` — **3** entries.

Since sibling axes are walked in lock-step by sample index, and the numbers'
axis (length 3) is *shorter* than the `points` axis (length 4):

- **Sample 1** (`axis[1]`): every `points` sequence becomes 3 elements of
  `{x: -1.5, y: -1.5}`, and every number becomes `-1.5` — both axes still
  have a fresh entry at index 1.
- **Sample 2** (`axis[2]`): every `points` sequence becomes 3 elements of
  `{x: 1.5, y: 1.5}`, and every number becomes `1.5` — both axes still have a
  fresh entry at index 2. This is why `Test_AcLoadSharingRequest_2.json` shows
  every point and every number at `1.5`.
- **Sample 3** (`axis[3]`): the `points` axis still has a 4th entry — the
  *max length* boundary test, which grows the sequence to 21 elements but
  intentionally leaves every element at its **default** (`x: 0.0, y: 0.0`),
  because that entry exists only to test the sequence's **length** boundary,
  not to re-test element content (mixing both would need extra samples for
  no additional coverage). Meanwhile the numbers' axis has already been
  exhausted at index 2, so each number simply **holds** its last value
  (`1.5`) instead of resetting to `0`. This is why
  `Test_AcLoadSharingRequest_3.json` shows 21 zero-valued points alongside
  numbers still at `1.5`: two independent members, each following their own
  axis at their own pace, sampled together in the same row.

## Report contents

[`generate_data.py`](generate_data.py) creates
`../generated/reports/generation_report.md`. It
contains total topic, valid-sample, invalid-sample, and appendable sample-pair
counts. Its per-topic table includes the appendable pairs as a separate column.
The generator verifies that each extended appendable sample has one matching
original sample before writing that count. The report does not contain the
member-value matrix.

[`check_member_value_coverage.py`](check_member_value_coverage.py)
also creates these CSV reports:

- `../generated/reports/invalid_sample_report.csv` has one row per invalid sample.
  Each row identifies the topic, complete member path, original `@min`, `@max`,
  or `@range` annotation, tested value, and JSON/XML files. File paths are
  relative to the CSV's directory.
- `../generated/reports/appendable_sample_report.csv` has one row for every
  struct occurrence in the appendable samples. Each row gives the qualified
  struct name, whether `extraMember` was added, the extension decision, the
  immediate containing type and member, the qualified top-level DDS data type,
  topic, sample member path, and corresponding JSON/XML sample files. Root
  structs have empty containing-type and containing-member columns. Topic names
  and data types are separate columns; for example, topic
  `AcLoadSharingRequest` uses data type `tms::ac::LoadSharingRequest`.
  The checker verifies that all 37 appendable sample pairs exist and that every
  struct in the appendable model occurs in at least one sample.

[`check_member_value_coverage.py`](check_member_value_coverage.py)
creates the Markdown and CSV member-value
matrices. They show every expected rule value, the expected JSON
representation, whether it was found, and the first sample containing it.
Nested struct and sequence members use their complete paths, such as
`AcLoadSharingRequest.parameters.referenceFrequency.minimum.points[*].x`.

```text
generated/
  models/
    mil-std-3071_data_model_appendable.idl
    mil-std-3071_data_model_appendable.xml
  data/
    valid_samples/
      json/
        Reply/
          Test_Reply_0.json      # baseline
          Test_Reply_1.json      # sample 1 (one or more members advanced)
          ...
      xml/
        Reply/
          Test_Reply_0.xml
          ...
    invalid_samples/
      json/
        Reply/
          Test_invalid_Reply_0.json
          ...
      xml/
        Reply/
          Test_invalid_Reply_0.xml
          ...
    appendable/
      extended/
      not_extended/
  reports/
    generation_report.md       # sample-count report generated by the generator
    member_value_coverage.md   # standalone readable member/value matrix
    member_value_coverage.csv  # filterable member/value matrix
    invalid_sample_report.csv  # invalid member/annotation/file mapping
    appendable_sample_report.csv # struct extension inventory
  test_suite.py
```

## Usage

The canonical shell script is `generate_tms_elements.sh` at the repository
root. Run the complete generation and validation sequence from that directory:

```bash
./generate_tms_elements.sh 2.0.3-prerelease2
```

The script passes every path explicitly. The individual Python tools remain
available for focused development. From the repository root, inspect their
command-line options with (replace the version as needed):

```bash
.venv/bin/python tactical_microgrid/resources/create_appendable_types.py --tms-version 2.0.3-prerelease2 --help
.venv/bin/python tactical_microgrid/resources/check_appendable_types.py --tms-version 2.0.3-prerelease2 --help
.venv/bin/python tactical_microgrid/resources/generate_data.py --tms-version 2.0.3-prerelease2 --help
.venv/bin/python tactical_microgrid/resources/check_member_value_coverage.py --tms-version 2.0.3-prerelease2 --help
.venv/bin/python tactical_microgrid/resources/generate_test_suite.py --tms-version 2.0.3-prerelease2 --help
```

`test_suite_builder.py` is an imported module and has no command-line entry
point. `generate_tms_elements.sh` supplies explicit paths to every executable
tool; defaults are provided only for focused local use where applicable.

### Generator options

| Option | Default | Description |
|--------|---------|-------------|
| `--tms-version` | Required | TMS specification version under `tactical_microgrid/spec` |
| `--csv` | `tactical_microgrid/spec/.../mil-std-3071_topics.csv` | Path to the topics CSV |
| `--xml-model` | `tactical_microgrid/spec/.../mil-std-3071_data_model_xtypes_warning.xml` | Path to the prerelease2 data model XML |
| `--json-dir` | `tactical_microgrid/generated/data/valid_samples/json` | Root output directory for valid JSON samples |
| `--xml-dir` | `tactical_microgrid/generated/data/valid_samples/xml` | Root output directory for valid XML samples |
| `--invalid-json-dir` | `tactical_microgrid/generated/data/invalid_samples/json` | Root output directory for invalid JSON samples |
| `--invalid-xml-dir` | `tactical_microgrid/generated/data/invalid_samples/xml` | Root output directory for invalid XML samples |
| `--report` | `tactical_microgrid/generated/reports/generation_report.md` | Path to the generated sample-count report |

### Coverage checker options

| Option | Default | Description |
|--------|---------|-------------|
| `--tms-version` | Required | TMS specification version under `tactical_microgrid/spec` |
| `--csv` | `tactical_microgrid/spec/.../mil-std-3071_topics.csv` | Path to the topics CSV |
| `--xml-model` | `tactical_microgrid/spec/.../mil-std-3071_data_model_xtypes_warning.xml` | Path to the prerelease2 data model XML |
| `--json-dir` | `tactical_microgrid/generated/data/valid_samples/json` | Root input directory containing valid JSON samples |
| `--invalid-json-dir` | `tactical_microgrid/generated/data/invalid_samples/json` | Root input directory containing invalid JSON samples |
| `--invalid-xml-dir` | `tactical_microgrid/generated/data/invalid_samples/xml` | Root input directory containing invalid XML samples |
| `--appendable-xml-model` | `tactical_microgrid/generated/models/mil-std-3071_data_model_appendable.xml` | Extended model used to validate struct coverage |
| `--appendable-json-dir` | `tactical_microgrid/generated/data/appendable/extended/json` | Root input directory containing appendable JSON samples |
| `--appendable-xml-dir` | `tactical_microgrid/generated/data/appendable/extended/xml` | Root input directory containing appendable XML samples |
| `--matrix-report` | `tactical_microgrid/generated/reports/member_value_coverage.md` | Path to the standalone Markdown matrix |
| `--csv-report` | `tactical_microgrid/generated/reports/member_value_coverage.csv` | Path to the generated CSV matrix |
| `--invalid-csv-report` | `tactical_microgrid/generated/reports/invalid_sample_report.csv` | Invalid member, annotation, value, and sample-file CSV |
| `--appendable-csv-report` | `tactical_microgrid/generated/reports/appendable_sample_report.csv` | Struct extension, topic, member-path, and sample-file CSV |
