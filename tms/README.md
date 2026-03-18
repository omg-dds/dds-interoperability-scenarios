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
    --tms-topic-desc tms/spec/mil-std-3071_data_flows/mil-std-3071_topics.csv \
    --xml-datamodel tms/spec/mil-std-3071_data_flows/mil-std-3071_data_model.xml \
    --json-data-dir tms/data/json \
    --xml-data-dir tms/data/xml \
    --qos-file tms/spec/mil-std-3071_data_flows/mil-std-3071_qos_library.xml \
    -o tms/initial_report.xml
```

This produces a JUnit XML report at `tms/initial_report.xml`.

## Generating the XLSX report

Once `initial_report.xml` exists, generate a human-readable Excel report:

```bash
python generate_xlsx_report.py \
    -i tms/initial_report.xml \
    -o tms/initial_report.xlsx
```

Open `tms/initial_report.xlsx` in any spreadsheet application to view:

- A **Summary** sheet with passed/total counts per product and per product pair
- A **Test Descriptions** sheet listing all test names and titles (not working yet)
- One sheet per product showing per-test results as publisher and subscriber
