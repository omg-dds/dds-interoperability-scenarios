#!/usr/bin/env bash
#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$repo_root"

case $(uname -s) in
    Darwin|Linux) ;;
    *)
        echo 'generate_tms_elements.sh supports only Darwin and Linux.' >&2
        exit 1
        ;;
esac

if [[ $# -ne 1 ]]; then
    echo "Usage: $0 <TMS version>" >&2
    exit 2
fi

version=$1
spec=tactical_microgrid/spec/$version
if [[ ! -d "$spec" ]]; then
    echo "TMS specification not found: $spec" >&2
    exit 1
fi
model=mil-std-3071_data_model_xtypes_warning
for input in "$spec/$model.idl" "$spec/$model.xml" \
             "$spec/mil-std-3071_topics.csv" "$spec/mil-std-3071_qos_library.xml"; do
    if [[ ! -f "$input" ]]; then
        echo "TMS input not found: $input" >&2
        exit 1
    fi
done

venv=$repo_root/.venv
python=$venv/bin/python
if [[ ! -x "$python" ]]; then
    bootstrap_python=${PYTHON:-python3}
    if ! command -v "$bootstrap_python" >/dev/null 2>&1; then
        echo "Python interpreter not found: $bootstrap_python" >&2
        exit 1
    fi
    echo "Creating virtual environment at $venv"
    "$bootstrap_python" -m venv "$venv"
fi

"$python" - "$venv" <<'PY'
from pathlib import Path
import sys

expected = Path(sys.argv[1]).resolve()
actual = Path(sys.prefix).resolve()
if sys.prefix == sys.base_prefix or actual != expected:
    raise SystemExit(
        f'Expected virtual environment {expected}, but Python uses {actual}')
PY

"$python" -m pip install --disable-pip-version-check \
    --requirement requirements.txt

generated=tactical_microgrid/generated
models=$generated/models
data=$generated/data
reports=$generated/reports

rm -rf "$generated"
mkdir -p "$models" "$data" "$reports"

"$python" tactical_microgrid/resources/create_appendable_types.py \
    --tms-version "$version" \
    --idl-input "$spec/$model.idl" \
    --xml-input "$spec/$model.xml" \
    --idl-output "$models/mil-std-3071_data_model_appendable.idl" \
    --xml-output "$models/mil-std-3071_data_model_appendable.xml"

"$python" tactical_microgrid/resources/check_appendable_types.py \
    --tms-version "$version" \
    --original-idl "$spec/$model.idl" \
    --appendable-idl "$models/mil-std-3071_data_model_appendable.idl" \
    --original-xml "$spec/$model.xml" \
    --appendable-xml "$models/mil-std-3071_data_model_appendable.xml"

"$python" tactical_microgrid/resources/generate_data.py \
    --tms-version "$version" \
    --all \
    --csv "$spec/mil-std-3071_topics.csv" \
    --xml-model "$spec/$model.xml" \
    --json-dir "$data/valid_samples/json" \
    --xml-dir "$data/valid_samples/xml" \
    --invalid-json-dir "$data/invalid_samples/json" \
    --invalid-xml-dir "$data/invalid_samples/xml" \
    --report "$reports/generation_report.md" \
    --appendable-xml-model "$models/mil-std-3071_data_model_appendable.xml" \
    --appendable-json-dir "$data/appendable/extended/json" \
    --appendable-xml-dir "$data/appendable/extended/xml" \
    --appendable-original-json-dir "$data/appendable/not_extended/json" \
    --appendable-original-xml-dir "$data/appendable/not_extended/xml"

"$python" tactical_microgrid/resources/check_member_value_coverage.py \
    --tms-version "$version" \
    --csv "$spec/mil-std-3071_topics.csv" \
    --xml-model "$spec/$model.xml" \
    --json-dir "$data/valid_samples/json" \
    --invalid-json-dir "$data/invalid_samples/json" \
    --invalid-xml-dir "$data/invalid_samples/xml" \
    --appendable-xml-model "$models/mil-std-3071_data_model_appendable.xml" \
    --appendable-json-dir "$data/appendable/extended/json" \
    --appendable-xml-dir "$data/appendable/extended/xml" \
    --matrix-report "$reports/member_value_coverage.md" \
    --csv-report "$reports/member_value_coverage.csv" \
    --invalid-csv-report "$reports/invalid_sample_report.csv" \
    --appendable-csv-report "$reports/appendable_sample_report.csv"

"$python" tactical_microgrid/resources/generate_test_suite.py \
    --tms-version "$version" \
    --csv "$spec/mil-std-3071_topics.csv" \
    --xml-model "$spec/$model.xml" \
    --json-dir "$data/valid_samples/json" \
    --xml-dir "$data/valid_samples/xml" \
    --qos-file "$spec/mil-std-3071_qos_library.xml" \
    --invalid-json-dir "$data/invalid_samples/json" \
    --invalid-xml-dir "$data/invalid_samples/xml" \
    --appendable-xml-model "$models/mil-std-3071_data_model_appendable.xml" \
    --appendable-json-dir "$data/appendable/extended/json" \
    --appendable-xml-dir "$data/appendable/extended/xml" \
    --appendable-original-json-dir "$data/appendable/not_extended/json" \
    --appendable-original-xml-dir "$data/appendable/not_extended/xml" \
    --output "$generated/test_suite.py"
