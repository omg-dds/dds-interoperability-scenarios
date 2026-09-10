#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

"""Check generated JSON samples against the member value-generation rules."""

import argparse
import csv
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from create_appendable_types import key_struct_names
from generate_data import DDSSampleGenerator


MISSING = object()
PATH_PART = re.compile(r'([^.[\]]+)|\[(\*|\d+)\]')
INVALID_MEMBER = re.compile(r'([A-Za-z_][\w.\[\]*]*): INVALID value')
INVALID_VALUE = re.compile(
    r'INVALID value ([^ ]+) \((below|above) declared (min|max)=([^\)]+)\)')


@dataclass
class MatrixRow:
    topic: str
    member: str
    category: str
    rule: str
    expected: object
    member_type: str = ''
    found_in: Optional[str] = None
    applies_to: set = field(default_factory=set)
    label_override: Optional[str] = None


def parse_path(path, topic):
    relative = path[len(topic):].lstrip('.') if path.startswith(topic) else path
    return [name or index
            for name, index in PATH_PART.findall(relative)]


def value_at_path(value, path, topic):
    parts = parse_path(path, topic)

    def descend(current, index):
        if index == len(parts):
            return current
        part = parts[index]
        if part == '*':
            if not isinstance(current, list):
                return MISSING
            values = [descend(item, index + 1) for item in current]
            return MISSING if any(item is MISSING for item in values) else values
        if part.isdigit():
            position = int(part)
            if not isinstance(current, list) or position >= len(current):
                return MISSING
            return descend(current[position], index + 1)
        if not isinstance(current, dict) or part not in current:
            return MISSING
        return descend(current[part], index + 1)

    return descend(value, 0)


def display_value(value):
    if value is MISSING:
        return '<omitted>'
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def canonical(value):
    if value is MISSING:
        return ('missing',)
    if isinstance(value, bool):
        return ('bool', value)
    if isinstance(value, (int, float)):
        return ('number', float(value))
    if isinstance(value, list):
        return ('list', tuple(canonical(item) for item in value))
    if isinstance(value, dict):
        return ('dict', tuple(sorted((key, canonical(item)) for key, item in value.items())))
    return ('value', value)


def load_samples(directory, pattern):
    if not directory.is_dir():
        return []
    samples = []
    for path in sorted(directory.glob(pattern)):
        try:
            samples.append((path.name, json.loads(path.read_text())))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f'Cannot read {path}: {error}') from error
    return samples


def add_valid_rows(rows, topic, expected_sample, descriptions, seen):
    for member, rule in descriptions.items():
        expected = value_at_path(expected_sample, member, topic)
        key = (member, rule, canonical(expected))
        if key not in seen:
            seen.add(key)
            rows.append(MatrixRow(topic, member, 'valid', rule, expected))


def changed_leaf_paths(before, after, path):
    if isinstance(before, dict) and isinstance(after, dict):
        paths = []
        for key in sorted(set(before) | set(after)):
            child_path = f'{path}.{key}' if path else key
            if key not in before or key not in after:
                paths.append(child_path)
            else:
                paths.extend(changed_leaf_paths(before[key], after[key], child_path))
        return paths
    if isinstance(before, list) and isinstance(after, list):
        paths = []
        for index in range(max(len(before), len(after))):
            child_path = f'{path}[{index}]'
            if index >= len(before) or index >= len(after):
                paths.append(child_path)
            else:
                paths.extend(changed_leaf_paths(before[index], after[index], child_path))
        return paths
    return [] if canonical(before) == canonical(after) else [path]


def expected_rows(generator, topic, type_name):
    default, default_desc, valid_variants, invalid_variants = generator.build(
        type_name, topic, None, frozenset())
    rows = []
    seen = set()
    add_valid_rows(rows, topic, default, default_desc, seen)

    for variant in valid_variants:
        sample = generator.apply_patch(default, variant['key_path'], variant['value'])
        add_valid_rows(rows, topic, sample, variant.get('leaf_desc', {}), seen)

    for variant in invalid_variants:
        sample = generator.apply_patch(default, variant['key_path'], variant['value'])
        invalid_members = INVALID_MEMBER.findall(variant['description'])
        changed = changed_leaf_paths(default, sample, topic)
        member = invalid_members[-1] if invalid_members else (changed[0] if changed else topic)
        expected = value_at_path(sample, member, topic)
        rows.append(MatrixRow(topic, member, 'invalid', variant['description'], expected))
    return rows


def required_rules(generator, topic, type_name):
    requirements = set()

    def add(path, rule):
        requirements.add((path, rule))

    def primitive_rules(primitive, path, field_info):
        if primitive in ('bool', 'boolean'):
            add(path, 'boolean = false (default)')
            add(path, 'boolean = true')
            return
        if primitive in ('char', 'char8'):
            add(path, "char = 'A' (default)")
            add(path, "char = 'Z' (other)")
            return

        is_float = 'float' in primitive
        is_unsigned = primitive.startswith('uint') or primitive == 'byte'
        parse = float if is_float else int
        minimum = field_info.get('min') if field_info else None
        maximum = field_info.get('max') if field_info else None
        try:
            lower = parse(minimum) if minimum is not None else None
            upper = parse(maximum) if maximum is not None else None
        except (TypeError, ValueError):
            lower = upper = None

        if lower is not None or upper is not None:
            effective_lower = lower if lower is not None else (0 if is_unsigned else (-7.0 if is_float else -7))
            effective_upper = upper if upper is not None else (7.0 if is_float else 7)
            default = 0 if effective_lower <= 0 <= effective_upper else effective_lower
            if is_float:
                default = float(default)
            add(path, f'default value = {default}')
            if effective_lower < 0 and effective_lower != default:
                add(path, f'negative boundary = {effective_lower} (min)')
            if effective_upper > 0 and effective_upper != default:
                add(path, f'positive boundary = {effective_upper} (max)')
            step = 0.5 if is_float else 1
            if lower is not None:
                invalid_value = lower - step
                if invalid_value >= generator.NUMERIC_LIMITS[primitive][0]:
                    add(path, f'INVALID value {invalid_value} (below declared min={lower})')
            if upper is not None:
                invalid_value = upper + step
                if invalid_value <= generator.NUMERIC_LIMITS[primitive][1]:
                    add(path, f'INVALID value {invalid_value} (above declared max={upper})')
            return

        add(path, 'default value = 0.0' if is_float else 'default value = 0')
        if is_unsigned:
            add(path, 'positive value = 7')
        elif is_float:
            add(path, 'negative decimal value = -1.5')
            add(path, 'positive decimal value = 1.5')
        else:
            add(path, 'negative value = -7')
            add(path, 'positive value = 7')

    def walk(current_type, path, field_info, visiting):
        resolved = generator.resolve_type(current_type)
        if resolved in generator.structs:
            if resolved in visiting:
                return
            for child in generator.structs[resolved]:
                child_path = f'{path}.{child["name"]}'
                if child.get('optional') == 'true':
                    add(child_path, 'NOT set (omitted)')
                walk(child['type'], child_path, child, visiting | {resolved})
            return
        if resolved in generator.enums:
            values = generator.enums[resolved]
            default = values[0] if values else 'ENUM_VALUE'
            add(path, f'enum = {default} (default)')
            if len(values) > 1 and values[-1] != default:
                add(path, f'enum = {values[-1]} (other; default = {default})')
            return
        if resolved in generator.unions:
            cases = generator.unions[resolved]['cases']
            if cases:
                default = cases[0]['values'][0] if cases[0]['values'] else 'case_0'
                add(path, f'union case = {default} (default)')
                if len(cases) > 1:
                    other = cases[-1]['values'][0] if cases[-1]['values'] else f'case_{len(cases) - 1}'
                    add(path, f'union case = {other} (other; default = {default})')
            return
        if resolved in generator.typedefs:
            typedef = generator.typedefs[resolved]
            primitive = typedef.get('type')
            if 'arrayDimensions' in typedef and primitive == 'char8':
                add(path, f'array (fixed length={generator._resolve_array_len(typedef)})')
                return
            if primitive == 'string':
                maximum = generator._resolve_string_maxlen(typedef)
                add(path, 'string empty (default)')
                short_length = min(3, maximum) if maximum is not None else 3
                if short_length > 0:
                    add(path, f'string value length={short_length}')
                if maximum is not None and maximum > 0 and maximum != short_length:
                    add(path, f'string max length={maximum}')
                return
            if primitive == 'nonBasic' or ('sequenceMaxLength' in typedef and primitive in generator.PRIMITIVES):
                maximum = generator._resolve_sequence_maxlen(typedef)
                short_length = min(3, maximum)
                add(path, f'sequence empty (default, max={maximum})')
                if short_length > 0:
                    add(path, f'length={short_length} (max={maximum})')
                    element_type = typedef.get('nonBasicTypeName') if primitive == 'nonBasic' else primitive
                    walk(element_type, f'{path}[*]', None, visiting)
                if maximum != 0 and maximum != short_length:
                    add(path, f'sequence max length={maximum}')
                return
            if primitive in generator.PRIMITIVES:
                primitive_rules(primitive, path, field_info)
                return
            walk(generator.bare(primitive), path, field_info, visiting)
            return
        primitive_rules(resolved, path, field_info)

    walk(type_name, topic, None, frozenset())
    return requirements


def normalized_rule(row):
    invalid = re.search(r'INVALID value [^;]+', row.rule)
    return invalid.group(0) if invalid else row.rule


def normalized_member(member):
    return re.sub(r'\[\d+\]', '[*]', member)


def member_type(generator, topic, topic_type, member):
    current_type = topic_type
    optional = False
    for part in parse_path(member, topic):
        if part == '*' or part.isdigit():
            resolved = generator.resolve_type(current_type)
            typedef = generator.typedefs.get(resolved)
            if typedef is None:
                continue
            current_type = (typedef.get('nonBasicTypeName')
                            if typedef.get('type') == 'nonBasic'
                            else typedef.get('type', current_type))
            continue

        resolved = generator.resolve_type(current_type)
        while resolved in generator.typedefs:
            typedef = generator.typedefs[resolved]
            target = (typedef.get('nonBasicTypeName')
                      if typedef.get('type') == 'nonBasic'
                      else typedef.get('type'))
            if not target or target in generator.PRIMITIVES:
                break
            resolved = generator.resolve_type(target)
        fields = generator.structs.get(resolved, [])
        matching_field = next((item for item in fields if item['name'] == part), None)
        if matching_field is not None:
            current_type = matching_field['type']
            optional = matching_field.get('optional') == 'true'

    resolved = generator.resolve_type(current_type)
    visited = set()
    while resolved in generator.typedefs and resolved not in visited:
        visited.add(resolved)
        typedef = generator.typedefs[resolved]
        if 'sequenceMaxLength' in typedef:
            kind = 'sequence'
            break
        if 'arrayDimensions' in typedef:
            kind = 'array'
            break
        current_type = (typedef.get('nonBasicTypeName')
                        if typedef.get('type') == 'nonBasic'
                        else typedef.get('type', current_type))
        resolved = generator.resolve_type(current_type)

    else:
        if resolved in generator.enums:
            kind = 'enum'
        elif resolved in generator.structs:
            kind = 'struct'
        elif resolved in generator.unions:
            kind = 'union'
        elif resolved == 'string':
            kind = 'string'
        elif resolved in ('bool', 'boolean'):
            kind = 'boolean'
        elif resolved in ('char', 'char8'):
            kind = 'character'
        elif resolved.startswith('float'):
            kind = 'float'
        elif resolved.startswith(('int', 'uint')) or resolved == 'byte':
            kind = 'int'
        else:
            kind = generator.bare(resolved)
    return f'[optional] {kind}' if optional else kind


def member_field(generator, topic, topic_type, member):
    current_type = topic_type
    current_field = None
    for part in parse_path(member, topic):
        if part == '*' or part.isdigit():
            typedef = generator.typedefs.get(generator.resolve_type(current_type))
            if typedef is not None:
                current_type = (typedef.get('nonBasicTypeName')
                                if typedef.get('type') == 'nonBasic'
                                else typedef.get('type', current_type))
            continue

        resolved = generator.resolve_type(current_type)
        while resolved in generator.typedefs:
            typedef = generator.typedefs[resolved]
            target = (typedef.get('nonBasicTypeName')
                      if typedef.get('type') == 'nonBasic'
                      else typedef.get('type'))
            if not target:
                break
            resolved = generator.resolve_type(target)
        current_field = next(
            (item for item in generator.structs.get(resolved, [])
             if item['name'] == part), None)
        if current_field is None:
            return None
        current_type = current_field['type']
    return current_field


def range_annotation(generator, topic, topic_type, member):
    field_info = member_field(generator, topic, topic_type, member)
    if field_info is None:
        raise ValueError(f'Cannot find model metadata for {member}')
    minimum = field_info.get('min')
    maximum = field_info.get('max')
    if minimum is not None and maximum is not None:
        return f'@range(min={minimum}, max={maximum})'
    if minimum is not None:
        return f'@min({minimum})'
    if maximum is not None:
        return f'@max({maximum})'
    raise ValueError(f'Invalid sample member has no range annotation: {member}')


def tested_value(row):
    if row.label_override is not None:
        return row.label_override
    if row.expected is MISSING:
        return 'not set'

    invalid = INVALID_VALUE.search(row.rule)
    if invalid:
        value, direction, _bound_name, bound = invalid.groups()
        boundary = 'minimum' if direction == 'below' else 'maximum'
        return f'{value} ({direction} {boundary} {bound})'

    if row.member_type.endswith('string'):
        if 'string empty' in row.rule:
            return 'empty string'
        max_length = re.search(r'string max length=(\d+)', row.rule)
        if max_length:
            return f'maximum-length string ({max_length.group(1)})'
        value_length = re.search(r'string value length=(\d+)', row.rule)
        if value_length:
            return f'string length {value_length.group(1)}'

    if row.member_type.endswith('sequence'):
        if 'sequence empty' in row.rule:
            return 'empty sequence'
        max_length = re.search(r'sequence max length=(\d+)', row.rule)
        if max_length:
            return f'maximum-length sequence ({max_length.group(1)})'
        value_length = re.search(r'(?:^|; )length=(\d+)', row.rule)
        if value_length:
            return f'sequence length {value_length.group(1)}'

    return display_value(row.expected)


def find_coverage(rows, valid_samples, invalid_samples):
    for row in rows:
        candidates = invalid_samples if row.category == 'invalid' else valid_samples
        wanted = canonical(row.expected)
        for filename, sample in candidates:
            if canonical(value_at_path(sample, row.member, row.topic)) == wanted:
                row.applies_to.add(filename)
                if row.found_in is None:
                    row.found_in = filename


def order_by_member(rows):
    ordered_rows = []
    topic_rows = {}
    for row in rows:
        topic_rows.setdefault(row.topic, []).append(row)

    for rows_for_topic in topic_rows.values():
        children = {}
        member_paths = set()
        for row in rows_for_topic:
            parts = tuple('*' if part.isdigit() else part
                          for part in parse_path(row.member, row.topic))
            member_paths.add(parts)
            parent = ()
            for part in parts:
                children.setdefault(parent, {})
                children[parent].setdefault(part, None)
                parent += (part,)

        ranks = {}

        def visit(path):
            if path in member_paths:
                ranks[path] = len(ranks)
            for child in children.get(path, {}):
                visit(path + (child,))

        visit(())

        def value_rank(row):
            if '(default' in row.rule or 'default value' in row.rule:
                return 0
            if row.expected is MISSING:
                return 1
            if 'max length=' in row.rule:
                return 3
            if row.category == 'invalid':
                return 4
            return 2

        ordered_rows.extend(sorted(
            rows_for_topic,
            key=lambda row: (
                ranks[tuple('*' if part.isdigit() else part
                            for part in parse_path(row.member, row.topic))],
                value_rank(row))))
    return ordered_rows


def markdown_cell(value):
    return str(value).replace('|', '\\|').replace('\n', ' ')


def matrix_lines(rows):
    lines = [
        '| Topic | Member | Type | Value tested | Status | Samples |',
        '|---|---|---|---|---|---|',
    ]
    grouped_rows = {}
    for row in rows:
        key = (row.topic, row.member, row.member_type, tested_value(row))
        grouped_rows.setdefault(key, set()).update(row.applies_to)
    for key, applies_to in grouped_rows.items():
        status = 'PASS' if applies_to else 'MISSING'
        values = (*key, status, ', '.join(sorted(applies_to)))
        lines.append('| ' + ' | '.join(markdown_cell(value) for value in values) + ' |')
    return lines


def write_matrix_markdown(rows, output_path):
    passed = sum(row.found_in is not None for row in rows)
    lines = [
        '# Member Value Coverage Matrix',
        '',
        f'**Result:** {passed}/{len(rows)} rule values covered',
        '',
    ]
    lines.extend(matrix_lines(rows))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text('\n'.join(lines) + '\n')


def write_csv(rows, output_path):
    grouped_rows = {}
    for row in rows:
        key = (row.member, row.member_type, tested_value(row))
        grouped_rows.setdefault(key, set()).update(row.applies_to)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(('memberName', 'type', 'value tested', 'filenames'))
        for (member, member_type, rule), applies_to in grouped_rows.items():
            writer.writerow((member, member_type, rule,
                             ', '.join(sorted(applies_to))))


def report_relative_path(path, report_path):
    return Path(os.path.relpath(path, report_path.parent)).as_posix()


def write_invalid_csv(
        rows, generator, topic_types, invalid_json_root, invalid_xml_root,
        output_path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow((
            'topic', 'member', 'annotation', 'testedValue',
            'jsonFile', 'xmlFile'))
        for row in rows:
            if row.category != 'invalid':
                continue
            annotation = range_annotation(
                generator, row.topic, topic_types[row.topic], row.member)
            for filename in sorted(row.applies_to):
                json_path = invalid_json_root / row.topic / filename
                xml_path = invalid_xml_root / row.topic / Path(filename).with_suffix('.xml')
                if not xml_path.is_file():
                    raise ValueError(f'Missing invalid XML sample: {xml_path}')
                writer.writerow((
                    row.topic, row.member, annotation, display_value(row.expected),
                    report_relative_path(json_path, output_path),
                    report_relative_path(xml_path, output_path)))


def struct_occurrences(
        generator, type_name, sample, path, root_type=None,
        containing_type='', containing_member='', visiting=frozenset()):
    root_type = root_type or type_name
    resolved = generator.resolve_type(type_name)
    if resolved in generator.structs:
        if resolved in visiting or not isinstance(sample, dict):
            return []
        qualified_name = qualified_struct_name(
            generator, generator.bare(resolved), root_type)
        has_extra_member = any(
            member['name'] == 'extraMember'
            for member in generator.structs[resolved])
        if has_extra_member and sample.get('extraMember') != 1:
            raise ValueError(f'{path} does not contain extraMember=1')
        occurrences = [(
            qualified_name, containing_type, containing_member, path)]
        for member in generator.structs[resolved]:
            name = member['name']
            if name in sample:
                occurrences.extend(struct_occurrences(
                    generator, member['type'], sample[name], f'{path}.{name}',
                    root_type, qualified_name, name, visiting | {resolved}))
        return occurrences
    if resolved in generator.typedefs:
        typedef = generator.typedefs[resolved]
        target = (typedef.get('nonBasicTypeName')
                  if typedef.get('type') == 'nonBasic'
                  else typedef.get('type'))
        if 'sequenceMaxLength' in typedef:
            if not isinstance(sample, list) or not sample:
                return []
            return struct_occurrences(
                generator, target, sample[0], f'{path}[*]', root_type,
                containing_type, containing_member, visiting)
        if target:
            return struct_occurrences(
                generator, target, sample, path, root_type,
                containing_type, containing_member, visiting)
    if resolved in generator.unions and isinstance(sample, dict):
        discriminator = sample.get('_discriminator')
        for case in generator.unions[resolved]['cases']:
            if discriminator in case['values'] and case['name'] in sample:
                return struct_occurrences(
                    generator, case['type'], sample[case['name']],
                    f'{path}.{case["name"]}', root_type,
                    containing_type, containing_member, visiting)
    return []


def qualified_struct_name(generator, struct_name, topic_type):
    candidates = [
        name for name in generator.structs
        if '::' in name and generator.bare(name) == struct_name
    ]
    if len(candidates) == 1:
        return candidates[0]
    topic_scope = topic_type.split('::')[:-1]
    return max(
        candidates,
        key=lambda candidate: sum(
            left == right
            for left, right in zip(candidate.split('::')[:-1], topic_scope)))


def validate_appendable_structs(generator, excluded_structs):
    checked = set()
    for type_name, members in generator.structs.items():
        struct_name = generator.bare(type_name)
        if struct_name in checked:
            continue
        checked.add(struct_name)
        extra_members = [
            member for member in members
            if member['name'] == 'extraMember'
        ]
        should_have_extra_member = struct_name not in excluded_structs
        if should_have_extra_member and len(extra_members) != 1:
            raise ValueError(
                f'Appendable struct {struct_name} must contain one extraMember')
        if not should_have_extra_member and extra_members:
            raise ValueError(
                f'Appendable key struct {struct_name} must not contain extraMember')


def write_appendable_csv(
        generator, excluded_structs, json_root, xml_root, output_path):
    validate_appendable_structs(generator, excluded_structs)
    canonical_structs = {
        name: generator.structs[name]
        for name in generator.structs if '::' in name
    }
    struct_rows = []
    found_structs = set()
    for topic, data_type in generator.topic_type_map.items():
        json_path = json_root / topic / f'Test_{topic}_0.json'
        xml_path = xml_root / topic / f'Test_{topic}_0.xml'
        if not json_path.is_file() or not xml_path.is_file():
            raise ValueError(f'Missing appendable sample pair for {topic}')
        try:
            sample = json.loads(json_path.read_text())
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f'Cannot read {json_path}: {error}') from error
        occurrences = struct_occurrences(generator, data_type, sample, topic)
        for (struct_name, containing_type, containing_member,
             member_path) in occurrences:
            members = canonical_structs[struct_name]
            extra_member_added = any(
                member['name'] == 'extraMember' for member in members)
            found_structs.add(struct_name)
            struct_rows.append((
                struct_name,
                'yes' if extra_member_added else 'no',
                ('extended' if extra_member_added
                 else 'preserved structured key type'),
                containing_type,
                containing_member,
                data_type,
                topic,
                member_path,
                report_relative_path(json_path, output_path),
                report_relative_path(xml_path, output_path)))

    missing_structs = sorted(
        name for name in canonical_structs if name not in found_structs)
    if missing_structs:
        raise ValueError(
            'Appendable samples do not contain structs: '
            + ', '.join(missing_structs))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow((
            'structName', 'extraMemberAdded', 'extensionDecision',
            'containingType', 'containingMember', 'topLevelDataType',
            'topic', 'sampleMemberPath', 'jsonSample', 'xmlSample'))
        writer.writerows(sorted(set(struct_rows)))


def main():
    tactical_microgrid_dir = Path(__file__).resolve().parent.parent
    generated_dir = tactical_microgrid_dir / 'generated'
    generated_data_dir = generated_dir / 'data'
    reports_dir = generated_dir / 'reports'
    parser = argparse.ArgumentParser(
        description='Build a matrix proving that generated JSON samples cover every member value rule.')
    parser.add_argument('--tms-version', required=True,
                        help='TMS specification version.')
    parser.add_argument('--csv', type=Path)
    parser.add_argument('--xml-model', type=Path)
    parser.add_argument('--json-dir', default=generated_data_dir / 'valid_samples/json')
    parser.add_argument('--invalid-json-dir', default=generated_data_dir / 'invalid_samples/json')
    parser.add_argument('--invalid-xml-dir', default=generated_data_dir / 'invalid_samples/xml')
    parser.add_argument('--appendable-xml-model',
                        default=generated_dir / 'models/mil-std-3071_data_model_appendable.xml')
    parser.add_argument('--appendable-json-dir', default=generated_data_dir / 'appendable/extended/json')
    parser.add_argument('--appendable-xml-dir', default=generated_data_dir / 'appendable/extended/xml')
    parser.add_argument('--matrix-report', default=reports_dir / 'member_value_coverage.md')
    parser.add_argument('--csv-report', default=reports_dir / 'member_value_coverage.csv')
    parser.add_argument('--invalid-csv-report',
                        default=reports_dir / 'invalid_sample_report.csv')
    parser.add_argument('--appendable-csv-report',
                        default=reports_dir / 'appendable_sample_report.csv')
    args = parser.parse_args()

    spec_dir = (tactical_microgrid_dir / 'spec' / args.tms_version
                / 'mil-std-3071_data_flows')
    args.csv = args.csv or spec_dir / 'mil-std-3071_topics.csv'
    args.xml_model = args.xml_model or spec_dir / 'mil-std-3071_data_model.xml'

    try:
        generator = DDSSampleGenerator(args.csv, args.xml_model)
        topic_types = dict(generator.topic_type_map)
        json_root = Path(args.json_dir)
        rows = []
        missing_topics = []
        for topic, data_type in generator.topic_type_map.items():
            type_name = data_type if data_type in generator.structs or data_type in generator.typedefs \
                or data_type in generator.enums else generator.bare(data_type)
            topic_rows = expected_rows(generator, topic, type_name)
            valid_samples = load_samples(json_root / topic, f'Test_{topic}_*.json')
            invalid_samples = load_samples(Path(args.invalid_json_dir) / topic,
                                           f'Test_invalid_{topic}_*.json')
            if not valid_samples:
                missing_topics.append(topic)
            find_coverage(topic_rows, valid_samples, invalid_samples)
            for row in topic_rows:
                row.member_type = member_type(
                    generator, topic, data_type, row.member)
            represented_rules = {(normalized_member(row.member), normalized_rule(row))
                                 for row in topic_rows}
            for member, rule in sorted(required_rules(generator, topic, type_name) - represented_rules):
                topic_rows.append(MatrixRow(
                    topic=topic,
                    member=member,
                    category='rule-missing',
                    rule=rule,
                    expected=MISSING,
                    member_type=member_type(generator, topic, data_type, member),
                    label_override=f'MISSING RULE: {rule}',
                ))
            rows.extend(topic_rows)
    except (OSError, ValueError, KeyError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 2

    rows = order_by_member(rows)
    try:
        write_matrix_markdown(rows, Path(args.matrix_report))
        write_csv(rows, Path(args.csv_report))
        write_invalid_csv(
            rows, generator, topic_types, Path(args.invalid_json_dir),
            Path(args.invalid_xml_dir), Path(args.invalid_csv_report))
        appendable_generator = DDSSampleGenerator(
            args.csv, args.appendable_xml_model)
        excluded_structs = key_struct_names(Path(args.xml_model).read_text())
        write_appendable_csv(
            appendable_generator, excluded_structs,
            Path(args.appendable_json_dir),
            Path(args.appendable_xml_dir), Path(args.appendable_csv_report))
    except (OSError, ValueError, KeyError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 2
    missing_rows = [row for row in rows if row.found_in is None]
    print(f'Coverage: {len(rows) - len(missing_rows)}/{len(rows)} rule values covered')
    print(f'Markdown matrix: {args.matrix_report}')
    print(f'CSV matrix: {args.csv_report}')
    print(f'Invalid sample CSV: {args.invalid_csv_report}')
    print(f'Appendable sample CSV: {args.appendable_csv_report}')
    if missing_topics:
        print(f'Missing topic directories: {", ".join(missing_topics)}', file=sys.stderr)
    if missing_rows:
        print(f'MISSING: {len(missing_rows)} matrix row(s)', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())