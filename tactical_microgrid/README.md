# TMS Interoperability Tests

This directory contains the interoperability test suite for the **MIL-STD-3071 Tactical Microgrid Standard (TMS)**.

The **2.0.3-prerelease2** specification was downloaded from https://battery.army.mil/system-integrator-hub/tms/ at the following link https://battery.army.mil/wp-content/uploads/2026/09/DRAS-26-4206-1-MIL-STD-3071wChange2_DRAFT-20260714_DistroA.pdf.
The [data model XML](spec/2.0.3-prerelease2/mil-std-3071_data_model_xtypes_warning.xml)
was generated from the [IDL file](spec/2.0.3-prerelease2/mil-std-3071_data_model_xtypes_warning.idl).

## Prerequisites

- Darwin or Linux
- Python 3.9 or newer with `venv` support
- A built TMS test executable (see `src/cxx/`)

## Setup

The generation script creates the repository-local `.venv` when needed,
installs `requirements.txt`, verifies that it is using that environment, and
invokes every Python tool through `.venv/bin/python`. Activating the virtual
environment is not required.

The Python generation, validation, and suite-builder modules are stored under
[`tactical_microgrid/resources`](resources/README.md). The shell entry point is
[`generate_tms_elements.sh`](../generate_tms_elements.sh) at the repository
root. See the [resource guide](resources/README.md) for each script's role,
generated outputs, and focused command-line options.

Shared test result functions and data-file validation helpers are stored at the
repository root in [`test_suite_functions.py`](../test_suite_functions.py) and
[`test_suite_utilities.py`](../test_suite_utilities.py).

## Generating types and data

Generated models, samples, reports, and the test-suite module are not committed.
Generate and validate all of them from the repository root with the root-level
[`generate_tms_elements.sh`](../generate_tms_elements.sh):

```bash
./generate_tms_elements.sh 2.0.3-prerelease2
```

When `.venv` does not exist, set `PYTHON` to select the interpreter used to
create it, for example:

```bash
PYTHON=python3.11 ./generate_tms_elements.sh 2.0.3-prerelease2
```

The script clears and recreates only `tactical_microgrid/generated`, then
produces this layout:

```text
tactical_microgrid/generated/
  models/                 # generated appendable IDL and XML models
  data/
    valid_samples/        # valid JSON and XML samples
    invalid_samples/      # invalid JSON and XML samples
    appendable/           # extended and matching original samples
  reports/                # generation, coverage, invalid, and appendable reports
  test_suite.py           # static TMS_TestSuite dictionary
```

GitHub Actions calls the same script and uploads this directory as the
`generated-tms-inputs` artifact for debugging.

## Running all interoperability tests

Run the following command from the repository root to execute the valid,
invalid, and appendable test suites:

```bash
.venv/bin/python interoperability_report.py \
    --pub-exe <publisher_executable> \
    --sub-exe <subscriber_executable> \
    --suite tactical_microgrid.generated.test_suite \
    --type-object-version 2 \
    -x 2 \
    -v \
    -o tactical_microgrid/initial_report.xml
```

Replace `<publisher_executable>` and `<subscriber_executable>` with the test
applications for the products being tested.

For example, the following command uses a macOS arm64 build of RTI Connext DDS
7.7.0 for both the publisher and subscriber:

```bash
.venv/bin/python interoperability_report.py \
    --pub-exe ./tactical_microgrid/src/cxx/objs/arm64Darwin23clang16.0/connext_dds-7.7.0_test_main_macos \
    --sub-exe ./tactical_microgrid/src/cxx/objs/arm64Darwin23clang16.0/connext_dds-7.7.0_test_main_macos \
    --suite tactical_microgrid.generated.test_suite \
    --type-object-version 2 \
    -x 2 \
    -v \
    -o ./tactical_microgrid/initial_report.xml
```

Both commands write a JUnit XML report to `tactical_microgrid/initial_report.xml`.

Use `--test` to run selected cases instead of the complete suite. Multiple test
names may be provided separated by spaces.

## Tests performed

### Valid sample tests

Valid tests publish every generated sample under `generated/data/valid_samples`. The
publisher and subscriber use the original data model and the same sample
values. A test passes when the subscriber receives the sample with the expected
values and the publisher receives an identical echoed sample.

Valid data tests are named `Test_<topic>_<number>`. For example:

```bash
--test Test_DeviceInfo_0
```

The valid suite also includes Complete and Minimal TypeIdentifier checks for
each topic. These tests verify that the publisher and subscriber produce the
same TypeIdentifier for the original type.

### Invalid sample tests

The generated test suite includes numeric range violations under
`generated/data/invalid_samples`. Invalid tests pass when the publisher reports
`DATA_NOT_CORRECT` because the sample cannot be serialized and the subscriber
reports `DATA_NOT_RECEIVED`.

Invalid tests are named `Test_invalid_<topic>_<number>`. For example:

```bash
--test Test_invalid_DeviceInfo_0
```

### Appendable type tests

Appendable tests verify compatibility when an extended publisher communicates
with an original subscriber. The extended model appends `int32 extraMember` to
each struct except a struct used as the type of a `@key` member when that struct
does not declare any internal `@key` members. In that case, all members of the
referenced struct contribute to the key, so changing the struct would change
the key type. If the referenced struct declares internal `@key` members, only
those members contribute to the key and the struct may be extended. This rule
is applied recursively through structured key members.

The publisher sends one representative sample per topic with every declared
`extraMember` set to `1`. Other numeric values are nonzero, optional members
are present, and strings and sequences are populated below their maximum
bounds.

The original subscriber reads the compatible fields and echoes its original
type. The extended publisher verifies the original values and verifies that the
omitted, declared `extraMember` fields have the `int32` default value `0` in the
echo.

The appendable IDL/XML models and their extended/original representative
samples are generated under `generated/models` and
`generated/data/appendable`.

Appendable tests are named `Test_appendable_<topic>_0`; for `DeviceInfo`, the
test is `Test_appendable_DeviceInfo_0`.

## Generating the XLSX report

Once `initial_report.xml` exists, generate a human-readable Excel report:

```bash
.venv/bin/python generate_xlsx_report.py \
    -i tactical_microgrid/initial_report.xml \
    -o tactical_microgrid/initial_report.xlsx
```

Open `tactical_microgrid/initial_report.xlsx` in any spreadsheet application to view:

- A **Summary** sheet with passed/total counts per product and per product pair
- A **Test Descriptions** sheet listing all test names and titles (not working yet)
- One sheet per product showing per-test results as publisher and subscriber
