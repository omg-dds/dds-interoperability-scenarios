#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

"""Validate the generated appendable TMS IDL and XML models."""

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from create_appendable_types import key_struct_names


SCRIPT_DIR = Path(__file__).resolve().parent
GENERATED_MODELS_DIR = SCRIPT_DIR.parent / 'generated' / 'models'
DECLARATION_PATTERN = re.compile(
    r'^\s*(module|struct|union|enum)\s+([A-Za-z_][A-Za-z0-9_]*)[^;{]*\{')
CLOSING_PATTERN = re.compile(r'^\s*};')
IDL_EXTRA_MEMBER_PATTERN = re.compile(
    r'^\s*int32\s+extraMember\s*;\s*$')


def validate_appendable_idl(original, appendable, excluded_structs=frozenset()):
    declarations = []
    validated_structs = 0
    original_lines = original.splitlines(keepends=True)
    appendable_lines = appendable.splitlines(keepends=True)

    for line_number, line in enumerate(appendable_lines, start=1):
        if match := DECLARATION_PATTERN.match(line):
            declarations.append({
                'kind': match.group(1),
                'name': match.group(2),
                'has_extra_member': False,
            })

        if IDL_EXTRA_MEMBER_PATTERN.fullmatch(line.rstrip('\r\n')):
            if not declarations or declarations[-1]['kind'] != 'struct':
                raise ValueError(
                    f'IDL line {line_number}: extraMember is not inside a struct')
            if declarations[-1]['has_extra_member']:
                raise ValueError(
                    f'IDL line {line_number}: struct '
                    f'{declarations[-1]["name"]} has multiple extraMember fields')
            declarations[-1]['has_extra_member'] = True

        if CLOSING_PATTERN.match(line):
            if not declarations:
                raise ValueError(
                    f'IDL line {line_number}: unmatched declaration closing')
            declaration = declarations.pop()
            if declaration['kind'] == 'struct':
                excluded = declaration['name'] in excluded_structs
                if excluded and declaration['has_extra_member']:
                    raise ValueError(
                        f'IDL line {line_number}: structured key type '
                        f'{declaration["name"]} has an extraMember field')
                if not excluded and not declaration['has_extra_member']:
                    raise ValueError(
                        f'IDL line {line_number}: struct '
                        f'{declaration["name"]} has no extraMember field')
                if not excluded:
                    previous_line = appendable_lines[line_number - 2]
                    if not IDL_EXTRA_MEMBER_PATTERN.fullmatch(
                            previous_line.rstrip('\r\n')):
                        raise ValueError(
                            f'IDL line {line_number}: extraMember is not the '
                            f'final member of struct {declaration["name"]}')
                    validated_structs += 1

    if declarations:
        declaration = declarations[-1]
        raise ValueError(
            f'unclosed IDL {declaration["kind"]} {declaration["name"]}')
    if validated_structs == 0:
        raise ValueError('no structs found in appendable IDL')

    without_extra_members = ''.join(
        line for line in appendable_lines
        if not IDL_EXTRA_MEMBER_PATTERN.fullmatch(line.rstrip('\r\n')))
    if without_extra_members != original:
        raise ValueError(
            'appendable IDL contains changes other than extraMember fields')

    original_structs = sum(
        1 for line in original_lines
        if (match := DECLARATION_PATTERN.match(line))
        and match.group(1) == 'struct')
    if validated_structs + len(excluded_structs) != original_structs:
        raise ValueError(
            f'IDL struct count mismatch: original={original_structs}, '
            f'extended={validated_structs}, excluded={len(excluded_structs)}')

    return validated_structs


def _xml_signature(element):
    return (
        element.tag,
        tuple(sorted(element.attrib.items())),
        (element.text or '').strip(),
        tuple(_xml_signature(child) for child in element),
    )


def validate_appendable_xml(original, appendable, excluded_structs=frozenset()):
    original_root = ET.fromstring(original)
    appendable_root = ET.fromstring(appendable)
    original_structs = list(original_root.iter('struct'))
    appendable_structs = list(appendable_root.iter('struct'))

    if len(original_structs) != len(appendable_structs):
        raise ValueError(
            f'XML struct count mismatch: original={len(original_structs)}, '
            f'appendable={len(appendable_structs)}')
    if not appendable_structs:
        raise ValueError('no structs found in appendable XML')

    for struct in appendable_structs:
        extra_members = [
            member for member in struct.findall('member')
            if member.get('name') == 'extraMember']
        struct_name = struct.get('name', '<unnamed>')
        if struct_name in excluded_structs:
            if extra_members:
                raise ValueError(
                    f'XML structured key type {struct_name} has extraMember')
            continue
        if len(extra_members) != 1:
            raise ValueError(
                f'XML struct {struct_name} has {len(extra_members)} '
                f'extraMember fields')
        extra_member = extra_members[0]
        if extra_member.get('type') != 'int32' or len(extra_member.attrib) != 2:
            raise ValueError(
                f'XML struct {struct_name} has an invalid extraMember')
        if list(struct)[-1] is not extra_member:
            raise ValueError(
                f'XML extraMember is not the final member of struct '
                f'{struct_name}')
        struct.remove(extra_member)

    if _xml_signature(appendable_root) != _xml_signature(original_root):
        raise ValueError(
            'appendable XML contains changes other than extraMember fields')

    return len(appendable_structs) - len(excluded_structs)


def main():
    parser = argparse.ArgumentParser(
        description='Validate extraMember additions in appendable TMS models.')
    parser.add_argument('--tms-version', required=True,
                        help='TMS specification version.')
    parser.add_argument(
        '--original-idl', type=Path)
    parser.add_argument(
        '--appendable-idl', type=Path,
        default=GENERATED_MODELS_DIR / 'mil-std-3071_data_model_appendable.idl')
    parser.add_argument(
        '--original-xml', type=Path)
    parser.add_argument(
        '--appendable-xml', type=Path,
        default=GENERATED_MODELS_DIR / 'mil-std-3071_data_model_appendable.xml')
    args = parser.parse_args()

    spec_dir = (SCRIPT_DIR.parent / 'spec' / args.tms_version
                / 'mil-std-3071_data_flows')
    original_idl = args.original_idl or spec_dir / 'mil-std-3071_data_model.idl'
    original_xml = args.original_xml or spec_dir / 'mil-std-3071_data_model.xml'
    original_xml_source = original_xml.read_text()
    excluded_structs = key_struct_names(original_xml_source)

    idl_count = validate_appendable_idl(
        original_idl.read_text(), args.appendable_idl.read_text(),
        excluded_structs)
    xml_count = validate_appendable_xml(
        original_xml_source, args.appendable_xml.read_text(), excluded_structs)
    if idl_count != xml_count:
        raise ValueError(
            f'IDL/XML struct count mismatch: IDL={idl_count}, XML={xml_count}')
    print(f'Validated extraMember in {idl_count} IDL and XML structs')


if __name__ == '__main__':
    main()