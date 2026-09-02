#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

"""Generate deterministic JSON/XML test-data samples for MIL-STD-3071 (TMS) DDS topics.

Strategy: rolling / packed one-factor-at-a-time. For every struct, each
member's "interesting" values (recursively -- including members nested
inside structs and sequence elements) are lined up into an ordered list
(its value axis: default value first, then one entry per required rule
variant, e.g. negative/positive for numbers, empty/value/max for strings,
empty/element-values/max for sequences, and not-set/set for optional members).
Sibling members' axes are then
walked together in lock-step: sample N changes every member whose axis still
has an untested value at position N, while members whose axis is shorter
simply keep their last-reached value. This means several independent
members can change in the very same sample, and the total number of samples
for a struct is bounded by its member with the most values to cover, not by
the combinatorial product of all members. Every value listed in the rules is
still guaranteed to appear in some generated sample. See
tactical_microgrid/resources/README.md.
for the full rule set.

Members whose declared min/max range is violated get a *separate* set of
"invalid" samples (one per violated bound), unless `--valid-only` is used.
`--fixed-member NAME=JSON_VALUE` can hold selected members at one generated
value without changing their DDS type default.
"""
import argparse
import copy
import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.dom import minidom

# Sentinel meaning "this member is not set" (optional member absent).
OMIT = object()


class DDSSampleGenerator:
    PRIMITIVES = {'string', 'nonBasic', 'char8', 'byte', 'char', 'bool', 'boolean',
                  'int8', 'int16', 'int32', 'int64',
                  'uint8', 'uint16', 'uint32', 'uint64',
                  'float32', 'float64', 'float128'}
    NUMERIC_LIMITS = {
        'byte': (0, 2**8 - 1),
        'int8': (-2**7, 2**7 - 1),
        'int16': (-2**15, 2**15 - 1),
        'int32': (-2**31, 2**31 - 1),
        'int64': (-2**63, 2**63 - 1),
        'uint8': (0, 2**8 - 1),
        'uint16': (0, 2**16 - 1),
        'uint32': (0, 2**32 - 1),
        'uint64': (0, 2**64 - 1),
        'float32': (-3.4028234663852886e38, 3.4028234663852886e38),
        'float64': (-1.7976931348623157e308, 1.7976931348623157e308),
        'float128': (-1.1897314953572318e4932, 1.1897314953572318e4932),
    }

    def __init__(self, csv_path, xml_path, fixed_member_values=None):
        self.topic_type_map = self._read_topic_type_map(csv_path)
        self.fixed_member_values = fixed_member_values or {}
        (self.structs, self.typedefs, self.enums,
         self.consts, self.unions) = self._parse_types_from_xml(xml_path)

    # -----------------------------------------------------------------------
    # Parsing
    # -----------------------------------------------------------------------

    def _read_topic_type_map(self, csv_path):
        topic_type = {}
        with open(csv_path, newline='') as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                topic = row['Topic'].strip()
                dtype = row['Data Type'].strip()
                if topic and dtype:
                    topic_type[topic] = dtype
        return topic_type

    def _parse_types_from_xml(self, xml_path):
        tree = ET.parse(xml_path)
        root = tree.getroot()
        structs = {}
        typedefs = {}
        enums = {}
        consts = {}
        unions = {}

        def _walk(elem, ns):
            tag = elem.tag
            name = elem.attrib.get('name', '')
            full = (ns + '::' + name).lstrip('::') if name else ns

            if tag == 'module':
                for child in elem:
                    _walk(child, full)

            elif tag == 'const':
                val = elem.attrib.get('value', '')
                try:
                    val = int(val)
                except ValueError:
                    pass
                consts[name] = val
                consts[full] = val

            elif tag == 'struct':
                fields = []
                for member in elem.findall('member'):
                    field_type = member.attrib.get('type')
                    if field_type == 'nonBasic':
                        field_type = member.attrib.get('nonBasicTypeName', 'nonBasic')
                    fields.append({
                        'name': member.attrib.get('name'),
                        'type': field_type,
                        'min': member.attrib.get('min'),
                        'max': member.attrib.get('max'),
                        'unit': member.attrib.get('unit'),
                        'optional': member.attrib.get('optional'),
                    })
                structs[full] = fields
                if name not in structs:
                    structs[name] = fields
                for child in elem:
                    _walk(child, full)

            elif tag == 'typedef':
                typedefs[full] = elem.attrib
                if name not in typedefs:
                    typedefs[name] = elem.attrib

            elif tag == 'enum':
                vals = [c.attrib.get('name') for c in elem
                        if c.tag in ('enumerator', 'enumValue')]
                enums[full] = vals
                if name not in enums:
                    enums[name] = vals

            elif tag == 'union':
                disc_elem = elem.find('discriminator')
                disc_type = disc_elem.attrib.get('type') if disc_elem is not None else None
                cases = []
                for case in elem.findall('case'):
                    disc_values = [d.attrib.get('value') for d in case.findall('caseDiscriminator')]
                    member = case.find('member')
                    if member is None:
                        continue
                    member_type = member.attrib.get('type')
                    if member_type == 'nonBasic':
                        member_type = member.attrib.get('nonBasicTypeName', 'nonBasic')
                    cases.append({
                        'values': disc_values,
                        'name': member.attrib.get('name'),
                        'type': member_type,
                    })
                unions[full] = {'discriminator_type': disc_type, 'cases': cases}
                if name not in unions:
                    unions[name] = unions[full]

            else:
                for child in elem:
                    _walk(child, ns)

        _walk(root, '')
        return structs, typedefs, enums, consts, unions

    # -----------------------------------------------------------------------
    # Type-name resolution helpers
    # -----------------------------------------------------------------------

    def bare(self, type_name):
        if type_name and '::' in type_name:
            return type_name.split('::')[-1]
        return type_name

    def resolve_type(self, type_name):
        if type_name in self.structs or type_name in self.enums or \
           type_name in self.typedefs or type_name in self.unions:
            return type_name
        name = self.bare(type_name)
        visited = set()
        while name in self.typedefs and name not in visited:
            visited.add(name)
            typedef = self.typedefs[name]
            t = typedef.get('type')
            if t and t not in self.PRIMITIVES and t not in self.enums and t not in self.structs:
                name = self.bare(t)
            else:
                break
        return name

    def _lookup_len_const(self, ref):
        if not ref:
            return None
        bare_key = ref.split('::')[-1].strip('()')
        if bare_key in self.consts:
            try:
                return int(self.consts[bare_key])
            except (ValueError, TypeError):
                pass
        if bare_key in self.typedefs:
            value = self.typedefs[bare_key].get('value')
            if value is not None:
                try:
                    return int(value)
                except (ValueError, TypeError):
                    pass
        try:
            return int(bare_key)
        except ValueError:
            return None

    def _resolve_array_len(self, typedef):
        return self._lookup_len_const(typedef.get('arrayDimensions', '1')) or 1

    def _resolve_string_maxlen(self, typedef):
        return self._lookup_len_const(typedef.get('stringMaxLength'))

    def _resolve_sequence_maxlen(self, typedef):
        return self._lookup_len_const(typedef.get('sequenceMaxLength')) or 3

    def deterministic_str(self, length, path):
        """Build a readable placeholder string like 'myDeviceId' truncated/padded to length."""
        leaf = path.split('.')[-1].split('::')[-1]
        index_suffix = ''
        if '[' in leaf:
            index_start = leaf.index('[')
            index_suffix = leaf[index_start:].strip('[]')
            leaf = leaf[:index_start]
        if length <= 0:
            return ''
        capitalized = leaf[0].upper() + leaf[1:] if leaf else leaf
        base = f'my{capitalized}_{index_suffix}' if index_suffix else f'my{capitalized}'
        fallback = f'{leaf}_{index_suffix}' if index_suffix else leaf
        seed = fallback if len(base) > length and len(fallback) <= length else base
        return (seed + ('_' * length))[:length]

    # -----------------------------------------------------------------------
    # Core recursive builder: returns (default_value, default_desc, valid_variants, invalid_variants)
    #   default_desc: dict {absolute_member_path: state_text} describing the
    #       CURRENT (default) value of every leaf member under this node,
    #       recursively -- used to report "the value of each member" even for
    #       members that a given sample never touches.
    #   valid_variants / invalid_variants: list of
    #       {'key_path': [...], 'value': ..., 'description': str, 'leaf_desc': {...}}
    #   key_path is relative to *this* node's default_value. leaf_desc (valid
    #   entries only) is the full {absolute_member_path: state_text} breakdown
    #   of every leaf member's value *at this specific variant/row*.
    #
    #   For structs/sequences, valid_variants are already the result of locally
    #   packing sibling members' value axes together (see _build_struct), so
    #   each entry there is normally a whole-node replacement (key_path == [])
    #   that may bundle several members' next untested value at once, and its
    #   leaf_desc already merges in every sibling member's current state
    #   (changed or not).
    #   invalid_variants stay isolated (one violated bound per sample) and are
    #   always relative patches, bubbled up unchanged (no leaf_desc).
    # -----------------------------------------------------------------------

    def build(self, type_name, path, field_info, visiting):
        resolved = self.resolve_type(type_name)

        if resolved in self.structs:
            return self._build_struct(resolved, path, visiting)

        if resolved in self.unions:
            return self._build_union(resolved, path, visiting)

        if resolved in self.enums:
            return self._build_enum(resolved, path)

        if resolved in self.typedefs:
            return self._build_typedef(resolved, path, field_info, visiting)

        return self._build_primitive(resolved, field_info, path)

    def _prefixed(self, variants, key):
        out = []
        for v in variants:
            item = {'key_path': [key] + v['key_path'], 'value': v['value'], 'description': v['description']}
            if 'leaf_desc' in v:
                item['leaf_desc'] = v['leaf_desc']
            out.append(item)
        return out

    def _build_struct(self, resolved, path, visiting):
        if resolved in visiting:
            # Recursive type already on the call stack: omit this field entirely.
            return OMIT, {}, [], []
        new_visiting = visiting | {resolved}

        # For each field, build its own "value axis": the default value first,
        # then one entry per required variant (not-set, then rule variants, for
        # optional fields). Sibling fields' axes are then walked in lock-step
        # below so several independent fields can change in the same sample.
        field_axes = []  # [(fname, [(value_or_OMIT, description_or_None, leaf_desc), ...]), ...]
        invalid = []
        for field in self.structs[resolved]:
            fname = field['name']
            fpath = f'{path}.{fname}'
            if fname in self.fixed_member_values:
                fixed_value = self.fixed_member_values[fname]
                field_axes.append((fname, [(
                    fixed_value, None,
                    {fpath: f'fixed generated value = {fixed_value}'})]))
                continue
            fdefault, fdefault_desc, fvalid, finvalid = self.build(field['type'], fpath, field, new_visiting)
            if fdefault is OMIT:
                continue
            invalid.extend(self._prefixed(finvalid, fname))

            axis = [(fdefault, None, fdefault_desc)]
            if field.get('optional') == 'true':
                axis.append((OMIT, f'{fpath}: optional member NOT set (omitted)',
                             {fpath: 'NOT set (omitted)'}))
            for v in fvalid:
                resolved_value = self.apply_patch(fdefault, v['key_path'], v['value'])
                axis.append((resolved_value, v['description'], v.get('leaf_desc', {})))
            field_axes.append((fname, axis))

        n = max((len(axis) for _, axis in field_axes), default=1)
        rows = []
        for i in range(n):
            row_obj = {}
            row_descs = []
            row_leaf_desc = {}
            for fname, axis in field_axes:
                idx = min(i, len(axis) - 1)
                val, desc, leaf_desc = axis[idx]
                if val is not OMIT:
                    row_obj[fname] = val
                if desc is not None and idx == i:
                    row_descs.append(desc)
                row_leaf_desc.update(leaf_desc)
            rows.append((row_obj, row_descs, row_leaf_desc))

        default_obj = rows[0][0]
        default_desc = rows[0][2]
        valid = [{'key_path': [], 'value': row_obj, 'description': '; '.join(row_descs), 'leaf_desc': row_leaf_desc}
                 for row_obj, row_descs, row_leaf_desc in rows[1:] if row_descs]
        return default_obj, default_desc, valid, invalid

    def _build_union(self, resolved, path, visiting):
        union = self.unions[resolved]
        cases = union['cases']
        if not cases:
            return {}, {}, [], []

        def case_sample(case, idx):
            mdefault, _mdefault_desc, _mvalid, _minvalid = self.build(
                case['type'], f'{path}.{case["name"]}', None, visiting)
            disc = case['values'][0] if case['values'] else f'case_{idx}'
            return {'_discriminator': disc, case['name']: mdefault}

        default = case_sample(cases[0], 0)
        default_desc = {path: f'union case = {default["_discriminator"]} (default)'}
        valid = []
        if len(cases) > 1:
            other = case_sample(cases[-1], len(cases) - 1)
            text = (f'union case = {other["_discriminator"]} '
                    f'(other; default = {default["_discriminator"]})')
            valid.append({'key_path': [], 'value': other, 'description': f'{path}: {text}',
                           'leaf_desc': {path: text}})
        return default, default_desc, valid, []

    def _build_enum(self, resolved, path):
        vals = self.enums[resolved]
        default = vals[0] if vals else 'ENUM_VALUE'
        default_desc = {path: f'enum = {default} (default)'}
        valid = []
        if len(vals) > 1 and vals[-1] != default:
            text = f'enum = {vals[-1]} (other; default = {default})'
            valid.append({'key_path': [], 'value': vals[-1], 'description': f'{path}: {text}',
                           'leaf_desc': {path: text}})
        return default, default_desc, valid, []

    def _build_typedef(self, resolved, path, field_info, visiting):
        typedef = self.typedefs[resolved]
        t = typedef.get('type')

        if 'arrayDimensions' in typedef and t == 'char8':
            length = self._resolve_array_len(typedef)
            return ['A'] * length, {path: f'array (fixed length={length})'}, [], []

        if t == 'string':
            return self._build_string(typedef, path)

        if t == 'nonBasic':
            seq_type = typedef.get('nonBasicTypeName', '')
            return self._build_sequence(typedef, seq_type, path, visiting)

        if 'sequenceMaxLength' in typedef and t in self.PRIMITIVES and t != 'string':
            return self._build_sequence(typedef, t, path, visiting)

        if t in self.PRIMITIVES:
            return self._build_primitive(t, field_info, path)

        # Alias to another named type.
        return self.build(self.bare(t), path, field_info, visiting)

    def _build_string(self, typedef, path):
        maxlen = self._resolve_string_maxlen(typedef)

        default = ''
        default_desc = {path: 'string empty (default)'}

        valid = []
        value_len = min(3, maxlen) if maxlen is not None else 3
        if value_len > 0:
            text = f'string value length={value_len}'
            valid.append({'key_path': [], 'value': self.deterministic_str(value_len, path),
                           'description': f'{path}: {text}', 'leaf_desc': {path: text}})
        if maxlen is not None and maxlen > 0 and maxlen != value_len:
            text = f'string max length={maxlen}'
            valid.append({'key_path': [], 'value': self.deterministic_str(maxlen, path),
                           'description': f'{path}: {text}', 'leaf_desc': {path: text}})
        return default, default_desc, valid, []

    def _build_sequence(self, typedef, elem_type, path, visiting):
        maxlen = self._resolve_sequence_maxlen(typedef)

        # DDS sequences have no minimum bound, so the baseline is always empty.
        baseline_len = 0

        # A short "workable" length used only to exercise the element type's
        # own internal variants (e.g. a struct element's members). The same
        # element value is applied to every position at this length, not just
        # the first one.
        work_len = min(3, maxlen)

        elem_default, elem_default_desc, elem_valid, elem_invalid = self.build(
            elem_type, f'{path}[0]', None, visiting)
        if elem_default is OMIT:
            baseline_len = 0
            work_len = 0
            elem_default = None

        default_list = [copy.deepcopy(elem_default) for _ in range(baseline_len)]
        default_desc = {path: f'sequence empty (default, max={maxlen})'}

        valid = []
        invalid = []

        if work_len > 0 and elem_default is not None:
            old_prefix = f'{path}[0]'
            new_prefix = f'{path}[*]'
            length_changes = work_len != baseline_len
            length_note = (f'length={work_len} (max={maxlen})' if length_changes
                           else f'length={work_len} (unchanged)')
            if length_changes:
                leaf_desc = {key.replace(old_prefix, new_prefix): description
                             for key, description in elem_default_desc.items()}
                leaf_desc[path] = length_note
                valid.append({
                    'key_path': [],
                    'value': [copy.deepcopy(elem_default) for _ in range(work_len)],
                    'description': f'{path}: {length_note}; all elements use defaults',
                    'leaf_desc': leaf_desc,
                })
            for v in elem_valid:
                patched_element = self.apply_patch(elem_default, v['key_path'], v['value'])
                seq_val = [copy.deepcopy(patched_element) for _ in range(work_len)]
                elem_text = v['description'].replace(old_prefix, new_prefix)
                leaf_desc = {k.replace(old_prefix, new_prefix): text
                             for k, text in v.get('leaf_desc', {}).items()}
                leaf_desc[path] = length_note
                valid.append({'key_path': [], 'value': seq_val,
                              'description': f'{path}: {length_note}; all elements -> {elem_text}',
                              'leaf_desc': leaf_desc})

            # Negative/invalid element values are injected into a single element
            # (index 0) of a work_len-length carrier sequence, built directly as
            # a whole-node replacement -- the baseline sequence may be empty, so
            # it cannot be patched at index 0 directly.
            for iv in elem_invalid:
                patched_element = self.apply_patch(elem_default, iv['key_path'], iv['value'])
                seq_val = [copy.deepcopy(patched_element)] + \
                    [copy.deepcopy(elem_default) for _ in range(work_len - 1)]
                invalid.append({'key_path': [], 'value': seq_val,
                                'description': f'{path}: {length_note}; element[0] -> {iv["description"]}'})

        if maxlen != baseline_len and maxlen != work_len:
            seq_val = [copy.deepcopy(elem_default) for _ in range(maxlen)] if elem_default is not None else []
            text = f'sequence max length={maxlen}'
            old_prefix = f'{path}[0]'
            new_prefix = f'{path}[*]'
            leaf_desc = {key.replace(old_prefix, new_prefix): description
                         for key, description in elem_default_desc.items()}
            leaf_desc[path] = text
            valid.append({'key_path': [], 'value': seq_val, 'description': f'{path}: {text}',
                           'leaf_desc': leaf_desc})

        return default_list, default_desc, valid, invalid

    def _build_primitive(self, type_name, field_info, path):
        def _variant(value, text):
            return {'key_path': [], 'value': value, 'description': f'{path}: {text}', 'leaf_desc': {path: text}}

        if type_name in ('bool', 'boolean'):
            return False, {path: 'boolean = false (default)'}, [_variant(True, 'boolean = true')], []

        if type_name in ('char', 'char8'):
            return 'A', {path: "char = 'A' (default)"}, [_variant('Z', "char = 'Z' (other)")], []

        is_float = 'float' in type_name
        is_unsigned = type_name.startswith('uint') or type_name == 'byte'
        parse = float if is_float else int

        min_v = field_info.get('min') if field_info else None
        max_v = field_info.get('max') if field_info else None

        if min_v is not None or max_v is not None:
            try:
                lo = parse(min_v) if min_v is not None else None
                hi = parse(max_v) if max_v is not None else None
            except (TypeError, ValueError):
                lo = hi = None
            if lo is not None or hi is not None:
                eff_lo = lo if lo is not None else (0 if is_unsigned else (-7.0 if is_float else -7))
                eff_hi = hi if hi is not None else (7.0 if is_float else 7)
                default = 0 if eff_lo <= 0 <= eff_hi else eff_lo
                if is_float:
                    default = float(default)
                default_desc = {path: f'default value = {default}'}

                valid = []
                if eff_lo < 0 and eff_lo != default:
                    valid.append(_variant(eff_lo, f'negative boundary = {eff_lo} (min)'))
                if eff_hi > 0 and eff_hi != default:
                    valid.append(_variant(eff_hi, f'positive boundary = {eff_hi} (max)'))

                step = 0.5 if is_float else 1
                invalid = []
                if lo is not None:
                    bad = lo - step
                    if bad >= self.NUMERIC_LIMITS[type_name][0]:
                        invalid.append({'key_path': [], 'value': bad,
                                        'description': f'{path}: INVALID value {bad} (below declared min={lo}); '
                                                        'communication is expected to be rejected/prevented'})
                if hi is not None:
                    bad = hi + step
                    if bad <= self.NUMERIC_LIMITS[type_name][1]:
                        invalid.append({'key_path': [], 'value': bad,
                                        'description': f'{path}: INVALID value {bad} (above declared max={hi}); '
                                                        'communication is expected to be rejected/prevented'})
                return default, default_desc, valid, invalid

        # Unconstrained numeric.
        if is_unsigned:
            return 0, {path: 'default value = 0'}, [_variant(7, 'positive value = 7')], []
        if is_float:
            return 0.0, {path: 'default value = 0.0'}, [
                _variant(-1.5, 'negative decimal value = -1.5'),
                _variant(1.5, 'positive decimal value = 1.5'),
            ], []
        return 0, {path: 'default value = 0'}, [
            _variant(-7, 'negative value = -7'),
            _variant(7, 'positive value = 7'),
        ], []

    def build_representative(self, type_name, path, field_info, visiting):
        resolved = self.resolve_type(type_name)

        if resolved in self.structs:
            if resolved in visiting:
                return OMIT
            result = {}
            new_visiting = visiting | {resolved}
            for field in self.structs[resolved]:
                name = field['name']
                if name in self.fixed_member_values:
                    result[name] = copy.deepcopy(self.fixed_member_values[name])
                    continue
                value = self.build_representative(
                    field['type'], f'{path}.{name}', field, new_visiting)
                if value is not OMIT:
                    result[name] = value
            return result

        if resolved in self.unions:
            cases = self.unions[resolved]['cases']
            if not cases:
                return {}
            case = cases[-1]
            discriminator = case['values'][0] if case['values'] else 'case_0'
            return {
                '_discriminator': discriminator,
                case['name']: self.build_representative(
                    case['type'], f'{path}.{case["name"]}', None, visiting),
            }

        if resolved in self.enums:
            values = self.enums[resolved]
            return values[-1] if values else 'ENUM_VALUE'

        if resolved in self.typedefs:
            typedef = self.typedefs[resolved]
            typedef_type = typedef.get('type')
            if 'arrayDimensions' in typedef and typedef_type == 'char8':
                return ['A'] * self._resolve_array_len(typedef)
            if typedef_type == 'string':
                maxlen = self._resolve_string_maxlen(typedef)
                length = 3 if maxlen is None else max(1, min(3, maxlen - 1))
                return self.deterministic_str(length, path)
            if 'sequenceMaxLength' in typedef:
                maxlen = self._resolve_sequence_maxlen(typedef)
                length = max(1, min(3, maxlen - 1))
                elem_type = (typedef.get('nonBasicTypeName', '')
                             if typedef_type == 'nonBasic' else typedef_type)
                element = self.build_representative(
                    elem_type, f'{path}[0]', None, visiting)
                return ([copy.deepcopy(element) for _ in range(length)]
                        if element is not OMIT else [])
            return self.build_representative(
                self.bare(typedef_type), path, field_info, visiting)

        if resolved in ('bool', 'boolean'):
            return True
        if resolved in ('char', 'char8'):
            return 'A'
        if resolved == 'string':
            return self.deterministic_str(3, path)

        is_float = 'float' in resolved
        parse = float if is_float else int
        min_value = field_info.get('min') if field_info else None
        max_value = field_info.get('max') if field_info else None
        lower = parse(min_value) if min_value is not None else None
        upper = parse(max_value) if max_value is not None else None
        candidate = 1.0 if is_float else 1
        if lower is not None and candidate < lower:
            candidate = lower
        if upper is not None and candidate > upper:
            candidate = upper
        if candidate == 0:
            negative = -1.0 if is_float else -1
            if ((lower is None or negative >= lower)
                    and (upper is None or negative <= upper)):
                candidate = negative
        return candidate

    # -----------------------------------------------------------------------
    # Applying variants / XML serialisation
    # -----------------------------------------------------------------------

    def apply_patch(self, base, key_path, value):
        if not key_path:
            # Whole-node replacement (e.g. a fully resolved struct/sequence row).
            return copy.deepcopy(value) if value is not OMIT else base
        obj = copy.deepcopy(base)
        cur = obj
        for k in key_path[:-1]:
            cur = cur[k]
        last = key_path[-1]
        if value is OMIT:
            if isinstance(cur, dict) and last in cur:
                del cur[last]
        else:
            cur[last] = value
        return obj

    def _value_to_xml_text(self, value):
        if isinstance(value, bool):
            return 'true' if value else 'false'
        elif isinstance(value, float):
            return f'{value:f}'
        else:
            return str(value)

    def _sample_to_xml_element(self, name, value):
        elem = ET.Element(name)
        if isinstance(value, dict):
            for k, v in value.items():
                elem.append(self._sample_to_xml_element(k, v))
        elif isinstance(value, list):
            for item in value:
                elem.append(self._sample_to_xml_element('item', item))
        else:
            elem.text = self._value_to_xml_text(value)
        return elem

    def _sample_to_xml_str(self, type_name, sample):
        root = self._sample_to_xml_element(type_name, sample)
        raw = ET.tostring(root, encoding='unicode')
        pretty = minidom.parseString(raw).toprettyxml(indent='  ')
        lines = pretty.splitlines()
        if lines and lines[0].startswith('<?xml'):
            lines = lines[1:]
        return '\n'.join(lines)

    # -----------------------------------------------------------------------
    # Output
    # -----------------------------------------------------------------------

    def generate_all(
            self, json_dir, xml_dir, invalid_json_dir=None,
            invalid_xml_dir=None, representative_only=False):
        json_root = Path(json_dir)
        xml_root = Path(xml_dir)
        invalid_json_root = Path(invalid_json_dir) if invalid_json_dir else None
        invalid_xml_root = Path(invalid_xml_dir) if invalid_xml_dir else None
        for d in (json_root, xml_root):
            d.mkdir(parents=True, exist_ok=True)
        if invalid_json_root is not None:
            assert invalid_xml_root is not None
            invalid_json_root.mkdir(parents=True, exist_ok=True)
            invalid_xml_root.mkdir(parents=True, exist_ok=True)

        report = {}
        for topic, dtype in self.topic_type_map.items():
            if dtype in self.structs or dtype in self.typedefs or dtype in self.enums:
                type_key = dtype
            else:
                type_key = self.bare(dtype)

            xml_tag = self.bare(type_key)

            if type_key not in self.structs and type_key not in self.typedefs and type_key not in self.enums:
                placeholder = {xml_tag: 'example'}
                (json_root / f'Test_{topic}_0.json').write_text(json.dumps(placeholder, indent=2))
                (xml_root / f'Test_{topic}_0.xml').write_text(self._sample_to_xml_str(xml_tag, placeholder))
                print(f"{topic}: type '{dtype}' not found in XML, wrote placeholder")
                report[topic] = {'type': dtype, 'valid_count': 1, 'invalid_count': 0}
                continue

            if representative_only:
                samples = [self.build_representative(
                    type_key, topic, None, frozenset())]
                invalid_samples = []
            else:
                default, _default_desc, valid_vars, invalid_vars = self.build(
                    type_key, topic, None, frozenset())
                samples = [default] + [
                    self.apply_patch(default, v['key_path'], v['value'])
                    for v in valid_vars]
                invalid_samples = [
                    self.apply_patch(default, v['key_path'], v['value'])
                    for v in invalid_vars]

            topic_json_dir = json_root / topic
            topic_xml_dir = xml_root / topic
            topic_json_dir.mkdir(parents=True, exist_ok=True)
            topic_xml_dir.mkdir(parents=True, exist_ok=True)
            for directory, extension in (
                    (topic_json_dir, 'json'), (topic_xml_dir, 'xml')):
                for old_sample in directory.glob(f'Test_{topic}_*.{extension}'):
                    old_sample.unlink()
            for i, sample in enumerate(samples):
                stem = f'Test_{topic}_{i}'
                (topic_json_dir / f'{stem}.json').write_text(json.dumps(sample, indent=2))
                (topic_xml_dir / f'{stem}.xml').write_text(self._sample_to_xml_str(xml_tag, sample))

            if invalid_json_root is None:
                print(f'{topic}: {len(samples)} valid samples')
                report[topic] = {
                    'type': dtype,
                    'valid_count': len(samples),
                    'invalid_count': 0,
                }
                continue

            assert invalid_xml_root is not None
            inv_json_dir = invalid_json_root / topic
            inv_xml_dir = invalid_xml_root / topic
            for directory, extension in (
                    (inv_json_dir, 'json'), (inv_xml_dir, 'xml')):
                if directory.is_dir():
                    for pattern in (
                            f'Test_{topic}_invalid_*.{extension}',
                            f'Test_invalid_{topic}_*.{extension}'):
                        for old_sample in directory.glob(pattern):
                            old_sample.unlink()

            if invalid_samples:
                inv_json_dir.mkdir(parents=True, exist_ok=True)
                inv_xml_dir.mkdir(parents=True, exist_ok=True)
                for i, sample in enumerate(invalid_samples):
                    stem = f'Test_invalid_{topic}_{i}'
                    (inv_json_dir / f'{stem}.json').write_text(json.dumps(sample, indent=2))
                    (inv_xml_dir / f'{stem}.xml').write_text(self._sample_to_xml_str(xml_tag, sample))

            print(f'{topic}: {len(samples)} valid samples, {len(invalid_samples)} invalid samples')
            report[topic] = {
                'type': dtype,
                'valid_count': len(samples),
                'invalid_count': len(invalid_samples),
            }
        return report

    def write_report(self, report, report_path):
        total_valid = sum(item['valid_count'] for item in report.values())
        total_invalid = sum(item['invalid_count'] for item in report.values())
        total_appendable = sum(
            item.get('appendable_count', 0) for item in report.values())
        include_appendable = any(
            'appendable_count' in item for item in report.values())
        lines = [
            '# TMS Data Sample Generation Report',
            '',
            f'**Total topics:** {len(report)}  ',
            f'**Total valid samples:** {total_valid}  ',
            f'**Total invalid samples:** {total_invalid}',
        ]
        if include_appendable:
            lines[-1] += '  '
            lines.append(f'**Total appendable samples:** {total_appendable}')
        lines.extend((
            '',
            '## Samples per topic',
            '',
            '| Topic | Data Type | Valid samples | Invalid samples |'
            + (' Appendable samples |' if include_appendable else ''),
            '|---|---|---:|---:|'
            + ('---:|' if include_appendable else ''),
        ))
        for topic, item in report.items():
            row = (
                f"| {topic} | `{item['type']}` | {item['valid_count']} | "
                f"{item['invalid_count']} |")
            if include_appendable:
                row += f" {item.get('appendable_count', 0)} |"
            lines.append(row)
        Path(report_path).write_text('\n'.join(lines) + '\n')


def main():
    tactical_microgrid_dir = Path(__file__).resolve().parent.parent
    spec_dir = tactical_microgrid_dir / 'spec' / 'mil-std-3071_data_flows'
    generated_dir = tactical_microgrid_dir / 'generated'
    generated_data_dir = generated_dir / 'data'
    reports_dir = generated_dir / 'reports'
    parser = argparse.ArgumentParser(
        description='Generate one-factor-at-a-time JSON/XML data samples for DDS types '
                    'defined in a MIL-STD-3071 data model XML.')
    parser.add_argument('--all', action='store_true',
                        help='Generate the standard valid, invalid, and '
                             'appendable sample sets.')
    parser.add_argument('--csv', default=str(spec_dir / 'mil-std-3071_topics.csv'),
                        help='Path to the topics CSV file.')
    parser.add_argument('--xml-model', default=str(spec_dir / 'mil-std-3071_data_model.xml'),
                        help='Path to the data model XML file.')
    parser.add_argument('--json-dir', default=str(generated_data_dir / 'valid_samples/json'),
                        help='Root output directory for valid JSON samples.')
    parser.add_argument('--xml-dir', default=str(generated_data_dir / 'valid_samples/xml'),
                        help='Root output directory for valid XML samples.')
    parser.add_argument('--invalid-json-dir', default=str(generated_data_dir / 'invalid_samples/json'),
                        help='Root output directory for invalid JSON samples.')
    parser.add_argument('--invalid-xml-dir', default=str(generated_data_dir / 'invalid_samples/xml'),
                        help='Root output directory for invalid XML samples.')
    parser.add_argument('--report', default=str(reports_dir / 'generation_report.md'),
                        help='Path to the generated sample-count report.')
    parser.add_argument('--appendable-xml-model',
                        help='Path to the appendable data model XML file.')
    parser.add_argument('--appendable-json-dir',
                        help='Root output directory for appendable JSON samples.')
    parser.add_argument('--appendable-xml-dir',
                        help='Root output directory for appendable XML samples.')
    parser.add_argument('--appendable-original-json-dir',
                        help='Root output directory for matching original JSON samples.')
    parser.add_argument('--appendable-original-xml-dir',
                        help='Root output directory for matching original XML samples.')
    parser.add_argument('--valid-only', action='store_true',
                        help='Generate valid samples only; do not write invalid samples.')
    parser.add_argument('--fixed-member', action='append', default=[],
                        metavar='NAME=JSON_VALUE',
                        help='Fix every struct member with NAME to one generated '
                             'JSON value, for example extraMember=1.')
    parser.add_argument('--representative-only', action='store_true',
                        help='Generate one populated, non-maximal valid sample '
                             'per topic.')
    args = parser.parse_args()

    if args.all:
        csv_path = (spec_dir / 'mil-std-3071_topics.csv'
                    if args.csv == parser.get_default('csv')
                    else Path(args.csv))
        original_model = (spec_dir / 'mil-std-3071_data_model.xml'
                          if args.xml_model == parser.get_default('xml_model')
                          else Path(args.xml_model))
        appendable_model = Path(args.appendable_xml_model) \
            if args.appendable_xml_model else (
                generated_dir / 'models'
                / 'mil-std-3071_data_model_appendable.xml')
        valid_json_dir = Path(args.json_dir) \
            if args.json_dir != parser.get_default('json_dir') \
            else generated_data_dir / 'valid_samples/json'
        valid_xml_dir = Path(args.xml_dir) \
            if args.xml_dir != parser.get_default('xml_dir') \
            else generated_data_dir / 'valid_samples/xml'
        invalid_json_dir = Path(args.invalid_json_dir) \
            if args.invalid_json_dir != parser.get_default('invalid_json_dir') \
            else generated_data_dir / 'invalid_samples/json'
        invalid_xml_dir = Path(args.invalid_xml_dir) \
            if args.invalid_xml_dir != parser.get_default('invalid_xml_dir') \
            else generated_data_dir / 'invalid_samples/xml'
        report_path = Path(args.report) \
            if args.report != parser.get_default('report') \
            else reports_dir / 'generation_report.md'
        appendable_json_dir = Path(args.appendable_json_dir) \
            if args.appendable_json_dir else generated_data_dir / 'appendable/extended/json'
        appendable_xml_dir = Path(args.appendable_xml_dir) \
            if args.appendable_xml_dir else generated_data_dir / 'appendable/extended/xml'
        original_json_dir = Path(args.appendable_original_json_dir) \
            if args.appendable_original_json_dir \
            else generated_data_dir / 'appendable/not_extended/json'
        original_xml_dir = Path(args.appendable_original_xml_dir) \
            if args.appendable_original_xml_dir \
            else generated_data_dir / 'appendable/not_extended/xml'
        generator = DDSSampleGenerator(csv_path, original_model)
        report = generator.generate_all(
            valid_json_dir, valid_xml_dir, invalid_json_dir, invalid_xml_dir)

        generator = DDSSampleGenerator(
            csv_path, appendable_model, {'extraMember': 1})
        appendable_report = generator.generate_all(
            appendable_json_dir, appendable_xml_dir,
            representative_only=True)

        generator = DDSSampleGenerator(csv_path, original_model)
        original_appendable_report = generator.generate_all(
            original_json_dir, original_xml_dir,
            representative_only=True)

        if appendable_report.keys() != original_appendable_report.keys():
            raise RuntimeError(
                'appendable extended/original reports contain different topics')
        for topic, item in appendable_report.items():
            appendable_count = item['valid_count']
            original_count = original_appendable_report[topic]['valid_count']
            if appendable_count != original_count:
                raise RuntimeError(
                    f'appendable sample count mismatch for {topic}: '
                    f'extended={appendable_count}, original={original_count}')
            report[topic]['appendable_count'] = appendable_count

        generator.write_report(report, report_path)

        print('Generated all standard sample sets')
        return

    fixed_member_values = {}
    for item in args.fixed_member:
        name, separator, value = item.partition('=')
        if not separator or not name:
            parser.error('--fixed-member must use NAME=JSON_VALUE')
        try:
            fixed_member_values[name] = json.loads(value)
        except json.JSONDecodeError as error:
            parser.error(f'invalid JSON value in --fixed-member {item}: {error}')

    generator = DDSSampleGenerator(
        args.csv, args.xml_model, fixed_member_values)
    report = generator.generate_all(
        args.json_dir, args.xml_dir,
        None if args.valid_only or args.representative_only else args.invalid_json_dir,
        None if args.valid_only or args.representative_only else args.invalid_xml_dir,
        representative_only=args.representative_only)
    generator.write_report(report, args.report)
    print(f'Report written to {args.report}')


if __name__ == '__main__':
    main()
