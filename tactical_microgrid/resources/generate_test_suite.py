#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

"""Generate a static Python test-suite dictionary from TMS models and samples."""

import argparse
from enum import Enum
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

import test_suite_functions as tsf
from tactical_microgrid.resources.test_suite_builder import tms_create_test_suite_from_csv


def python_expression(value, indent=0, multiline_list=False) -> str:
    if isinstance(value, Enum):
        return f'ReturnCode.{value.name}'
    if callable(value):
        if value.__module__ != tsf.__name__:
            raise ValueError(f'Unsupported test function: {value}')
        return f'tsf.{value.__name__}'
    if isinstance(value, dict):
        if not value:
            return '{}'
        child_indent = indent + 4
        entries = []
        for key, item in value.items():
            expression = python_expression(item, child_indent, key == 'apps')
            entries.append(f'{" " * child_indent}{key!r}: {expression}')
        return '{\n' + ',\n'.join(entries) + f'\n{" " * indent}}}'
    if isinstance(value, list):
        if not multiline_list:
            return '[' + ', '.join(
                python_expression(item, indent) for item in value) + ']'
        if not value:
            return '[]'
        items = [python_expression(item, indent) for item in value]
        child_indent = ' ' * (indent + len("'apps': ["))
        return '[' + f',\n{child_indent}'.join(items) + ']'
    if isinstance(value, tuple):
        suffix = ',' if len(value) == 1 else ''
        return '(' + ', '.join(python_expression(item, indent) for item in value) + suffix + ')'
    return repr(value)


def write_test_suite(test_suite, output_path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        '"""Generated TMS interoperability test suite. Do not edit."""\n\n'
        'from rtps_test_utilities import ReturnCode\n'
        'import test_suite_functions as tsf\n\n\n'
        f'TMS_TestSuite = {python_expression(test_suite)}\n')


def main():
    parser = argparse.ArgumentParser(
        description='Generate a Python dictionary for the TMS interoperability suite.')
    parser.add_argument('--tms-version', required=True,
                        help='TMS specification version.')
    parser.add_argument('--csv')
    parser.add_argument('--xml-model')
    parser.add_argument('--json-dir', required=True)
    parser.add_argument('--xml-dir', required=True)
    parser.add_argument('--qos-file')
    parser.add_argument('--invalid-json-dir', required=True)
    parser.add_argument('--invalid-xml-dir', required=True)
    parser.add_argument('--appendable-xml-model', required=True)
    parser.add_argument('--appendable-json-dir', required=True)
    parser.add_argument('--appendable-xml-dir', required=True)
    parser.add_argument('--appendable-original-json-dir', required=True)
    parser.add_argument('--appendable-original-xml-dir', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()

    tactical_microgrid_dir = Path(__file__).resolve().parent.parent
    spec_dir = (tactical_microgrid_dir / 'spec' / args.tms_version
                / 'mil-std-3071_data_flows')
    args.csv = args.csv or str(spec_dir / 'mil-std-3071_topics.csv')
    args.xml_model = args.xml_model or str(
        spec_dir / 'mil-std-3071_data_model.xml')
    args.qos_file = args.qos_file or str(
        spec_dir / 'mil-std-3071_qos_library.xml')

    test_suite = tms_create_test_suite_from_csv(
        csv_path=args.csv,
        datamodel_path=args.xml_model,
        data_json_dir=args.json_dir,
        data_xml_dir=args.xml_dir,
        qos_file=args.qos_file,
        invalid_data_json_dir=args.invalid_json_dir,
        invalid_data_xml_dir=args.invalid_xml_dir,
        appendable_datamodel_path=args.appendable_xml_model,
        appendable_data_json_dir=args.appendable_json_dir,
        appendable_data_xml_dir=args.appendable_xml_dir,
        appendable_original_data_json_dir=args.appendable_original_json_dir,
        appendable_original_data_xml_dir=args.appendable_original_xml_dir)
    write_test_suite(test_suite, args.output)
    print(f'Generated {len(test_suite)} tests in {args.output}')


if __name__ == '__main__':
    main()
