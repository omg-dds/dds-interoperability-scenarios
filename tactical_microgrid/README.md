# TMS Interoperability Tests

This directory contains the interoperability test suite for the **MIL-STD-3071 Tactical Microgrid Standard (TMS)**.

## Prerequisites

- Python 3.9
- A built TMS test executable (see `src/cxx/`)

## Setup

### 1. Create and activate a virtual environment

```bash
python3.9 -m venv .venv
source .venv/bin/activate      # macOS / Linux
# .venv\Scripts\activate       # Windows
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

## Running the interoperability tests

Run from the repository root. The following example tests RTI Connext DDS 7.7.0 against itself (pub and sub use the same executable):

```bash
python interoperability_report.py \
    --pub-exe <executable_publisher> \
    --sub-exe <executable_subscriber> \
    --tms-topic-desc tactical_microgrid/spec/mil-std-3071_data_flows/mil-std-3071_topics.csv \
    --xml-datamodel tactical_microgrid/spec/mil-std-3071_data_flows/mil-std-3071_data_model.xml \
    --json-data-dir tactical_microgrid/data/json \
    --xml-data-dir tactical_microgrid/data/xml \
    --qos-file tactical_microgrid/spec/mil-std-3071_data_flows/mil-std-3071_qos_library.xml \
    -o tactical_microgrid/initial_report.xml
```

This produces a JUnit XML report at `tactical_microgrid/initial_report.xml`.

For example, the following command runs the tests with a macOS arm64 build of RTI Connext DDS 7.7.0:

```bash
python interoperability_report.py \
    --pub-exe ./tactical_microgrid/src/cxx/objs/arm64Darwin23clang16.0/connext_dds-7.7.0_test_main_macos \
    --sub-exe ./tactical_microgrid/src/cxx/objs/arm64Darwin23clang16.0/connext_dds-7.7.0_test_main_macos \
    --qos-file ./tactical_microgrid/spec/mil-std-3071_data_flows/mil-std-3071_qos_library.xml \
    --xml-datamodel ./tactical_microgrid/spec/mil-std-3071_data_flows/mil-std-3071_data_model.xml \
    --json-data-dir ./tactical_microgrid/data/json/ \
    --xml-data-dir ./tactical_microgrid/data/xml/ \
    --tms-topic-desc ./tactical_microgrid/spec/mil-std-3071_data_flows/mil-std-3071_topics.csv \
    --type-object-version 2 \
    -x 2 \
    -v
```

Adjust the executable paths to match the executables directory.

## Generating the XLSX report

Once `initial_report.xml` exists, generate a human-readable Excel report:

```bash
python generate_xlsx_report.py \
    -i tactical_microgrid/initial_report.xml \
    -o tactical_microgrid/initial_report.xlsx
```

Open `tactical_microgrid/initial_report.xlsx` in any spreadsheet application to view:

- A **Summary** sheet with passed/total counts per product and per product pair
- A **Test Descriptions** sheet listing all test names and titles (not working yet)
- One sheet per product showing per-test results as publisher and subscriber
