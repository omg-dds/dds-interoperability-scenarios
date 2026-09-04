#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

"""Create TMS IDL/XML variants with one appended member in every struct."""

import argparse
import re
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
GENERATED_MODELS_DIR = SCRIPT_DIR.parent / 'generated' / 'models'


def append_idl_member(source):
    struct_pattern = re.compile(
        r'^([ \t]*)struct\s+[A-Za-z_][A-Za-z0-9_]*[^;{]*\{')
    struct_indents = []
    result = []
    count = 0

    for line in source.splitlines(keepends=True):
        if match := struct_pattern.match(line):
            struct_indents.append(match.group(1))

        if struct_indents:
            indent = struct_indents[-1]
            closing_pattern = re.compile(
                rf'^{re.escape(indent)}}};[ \t]*(?://.*)?(?:\r?\n)?$')
            if closing_pattern.match(line):
                newline = '\r\n' if line.endswith('\r\n') else '\n'
                result.append(f'{indent}    int32 extraMember;{newline}')
                struct_indents.pop()
                count += 1

        result.append(line)

    return ''.join(result), count


def append_xml_member(source):
    pattern = re.compile(r'^(\s*)</struct>$', re.MULTILINE)

    def replacement(match):
        indent = match.group(1)
        return (f'{indent}  <member name="extraMember" type="int32"/>\n'
            f'{match.group(0)}')

    result, count = pattern.subn(replacement, source)
    return result, count


def main():
    parser = argparse.ArgumentParser(
        description='Append int32 extraMember to every TMS struct.')
    parser.add_argument('--tms-version', required=True,
                        help='TMS specification version.')
    parser.add_argument('--idl-input', type=Path)
    parser.add_argument('--xml-input', type=Path)
    parser.add_argument('--idl-output', type=Path,
                        default=GENERATED_MODELS_DIR / 'mil-std-3071_data_model_appendable.idl')
    parser.add_argument('--xml-output', type=Path,
                        default=GENERATED_MODELS_DIR / 'mil-std-3071_data_model_appendable.xml')
    args = parser.parse_args()

    spec_dir = (SCRIPT_DIR.parent / 'spec' / args.tms_version
                / 'mil-std-3071_data_flows')
    idl_input = args.idl_input or spec_dir / 'mil-std-3071_data_model.idl'
    xml_input = args.xml_input or spec_dir / 'mil-std-3071_data_model.xml'

    idl, idl_count = append_idl_member(idl_input.read_text())
    xml, xml_count = append_xml_member(xml_input.read_text())
    if idl_count == 0 or idl_count != xml_count:
        raise RuntimeError(
            f'struct count mismatch: IDL={idl_count}, XML={xml_count}')

    args.idl_output.parent.mkdir(parents=True, exist_ok=True)
    args.xml_output.parent.mkdir(parents=True, exist_ok=True)
    args.idl_output.write_text(idl)
    args.xml_output.write_text(xml)
    print(f'Appended extraMember to {idl_count} structs')
    print(f'Wrote {args.idl_output}')
    print(f'Wrote {args.xml_output}')


if __name__ == '__main__':
    main()