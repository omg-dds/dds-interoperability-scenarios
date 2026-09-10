#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

"""Create TMS IDL/XML variants with appended members outside key closures."""

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
GENERATED_MODELS_DIR = SCRIPT_DIR.parent / 'generated' / 'models'


def key_struct_names(xml_source):
    root = ET.fromstring(xml_source)
    structs = {}
    for element in root.iter('struct'):
        name = element.get('name')
        if name:
            structs[name] = element
    typedefs = {}
    for element in root.iter('typedef'):
        name = element.get('name')
        target = element.get('nonBasicTypeName')
        if name and target:
            typedefs[name] = target

    def struct_name(type_name):
        visited = set()
        name = type_name.split('::')[-1]
        while name in typedefs and name not in visited:
            visited.add(name)
            name = typedefs[name].split('::')[-1]
        return name if name in structs else None

    excluded_structs = set()

    def visit_key_type(type_name, visiting=frozenset()):
        name = struct_name(type_name)
        if name is None or name in visiting:
            return
        key_members = [
            member for member in structs[name].findall('member')
            if member.get('key') == 'true'
        ]
        if not key_members:
            excluded_structs.add(name)
            return
        for member in key_members:
            nested_type = member.get('nonBasicTypeName')
            if nested_type:
                visit_key_type(nested_type, visiting | {name})

    for member in root.iter('member'):
        if member.get('key') == 'true':
            type_name = member.get('nonBasicTypeName')
            if type_name:
                visit_key_type(type_name)

    return excluded_structs


def append_idl_member(source, excluded_structs=None):
    excluded_structs = excluded_structs or frozenset()
    struct_pattern = re.compile(
        r'^([ \t]*)struct\s+([A-Za-z_][A-Za-z0-9_]*)[^;{]*\{')
    structs = []
    result = []
    count = 0

    for line in source.splitlines(keepends=True):
        if match := struct_pattern.match(line):
            structs.append((match.group(1), match.group(2)))

        if structs:
            indent, struct_name = structs[-1]
            closing_pattern = re.compile(
                rf'^{re.escape(indent)}}};[ \t]*(?://.*)?(?:\r?\n)?$')
            if closing_pattern.match(line):
                if struct_name not in excluded_structs:
                    newline = '\r\n' if line.endswith('\r\n') else '\n'
                    result.append(f'{indent}    int32 extraMember;{newline}')
                    count += 1
                structs.pop()

        result.append(line)

    return ''.join(result), count


def append_xml_member(source, excluded_structs=None):
    excluded_structs = excluded_structs or frozenset()
    pattern = re.compile(
        r'(?P<open>^(?P<indent>\s*)<struct\s+[^>]*name\s*=\s*'
        r'["\'](?P<name>[A-Za-z_][A-Za-z0-9_]*)["\'][^>]*>\n)'
        r'(?P<body>.*?)^(?P=indent)</struct>$',
        re.MULTILINE | re.DOTALL)
    count = 0

    def replacement(match):
        nonlocal count
        if match.group('name') in excluded_structs:
            return match.group(0)
        count += 1
        indent = match.group('indent')
        return (f'{match.group("open")}{match.group("body")}'
                f'{indent}  <member name="extraMember" type="int32"/>\n'
                f'{indent}</struct>')

    result = pattern.sub(replacement, source)
    return result, count


def main():
    parser = argparse.ArgumentParser(
        description='Append int32 extraMember outside structured key closures.')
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

    xml_source = xml_input.read_text()
    excluded_structs = key_struct_names(xml_source)
    idl, idl_count = append_idl_member(
        idl_input.read_text(), excluded_structs)
    xml, xml_count = append_xml_member(xml_source, excluded_structs)
    if idl_count == 0 or idl_count != xml_count:
        raise RuntimeError(
            f'struct count mismatch: IDL={idl_count}, XML={xml_count}')

    args.idl_output.parent.mkdir(parents=True, exist_ok=True)
    args.xml_output.parent.mkdir(parents=True, exist_ok=True)
    args.idl_output.write_text(idl)
    args.xml_output.write_text(xml)
    print(f'Appended extraMember to {idl_count} structs')
    print(f'Preserved {len(excluded_structs)} structured key types')
    print(f'Wrote {args.idl_output}')
    print(f'Wrote {args.xml_output}')


if __name__ == '__main__':
    main()