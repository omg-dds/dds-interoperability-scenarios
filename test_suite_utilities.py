#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

import os

def _stems(directory, extension):
    """
    Return relative file paths without extensions for all matching files below
    *directory* (e.g. ``Topic/Test_Topic_0`` for extension ``.json``).
    """
    if not os.path.isdir(directory):
        return set()
    stems = set()
    for root, _, files in os.walk(directory):
        for filename in files:
            if filename.lower().endswith(extension):
                relative_path = os.path.relpath(
                    os.path.join(root, filename), directory)
                stems.add(os.path.splitext(relative_path)[0])
    return stems


def validate_data_files(data_xml_dir, data_json_dir):
    """
    Validate that every XML data file has a matching JSON file and vice-versa.

    Raises a ``FileNotFoundError`` if any file exists in one directory but
    not in the other.  The error message lists every missing file so all
    problems are reported at once.
    """
    xml_stems  = _stems(data_xml_dir,  '.xml')
    json_stems = _stems(data_json_dir, '.json')

    only_xml  = xml_stems  - json_stems
    only_json = json_stems - xml_stems
    matched   = xml_stems  & json_stems

    errors = []
    for stem in sorted(only_xml):
        errors.append(f'  "{stem}.xml" in {data_xml_dir} has no matching '
                      f'"{stem}.json" in {data_json_dir}')
    for stem in sorted(only_json):
        errors.append(f'  "{stem}.json" in {data_json_dir} has no matching '
                      f'"{stem}.xml" in {data_xml_dir}')

    if errors:
        raise FileNotFoundError(
            'validate_data_files: missing counterpart files:\n'
            + '\n'.join(errors))

    print(f'validate_data_files: {len(matched)} matched pair(s) — OK')
    return matched
