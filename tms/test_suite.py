#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################
import csv
import os
import re
from rtps_test_utilities import ReturnCode
from . import test_suite_functions as tsf
from . import test_suite_utilities as tsu


def validate_topics_have_data(csv_path, data_json_dir):
    missing_topics = []
    with open(csv_path, mode='r') as csv_file:
        for row in csv.DictReader(csv_file):
            topic = row['Topic']
            if not any(re.match(rf'^Test_{re.escape(topic)}_\d+\.json$', f)
                       for f in os.listdir(data_json_dir)):
                missing_topics.append(topic)
    if missing_topics:
        raise FileNotFoundError(
            'validate_topics_have_data: no data files found for topics:\n'
            + '\n'.join(f'  {t}' for t in missing_topics))


def tms_create_test_suite_from_csv(csv_path, datamodel_path, data_xml_dir, data_json_dir, qos_file):
    tsu.validate_data_files(data_xml_dir, data_json_dir)
    validate_topics_have_data(csv_path, data_json_dir)

    test_suite_dict = {}

    with open(csv_path, mode='r') as csv_file:
        csv_reader = csv.DictReader(csv_file)
        for row in csv_reader:
            topic = row['Topic']
            test_suite_dict[f'test_{topic}_0'] = {
                'common_args': [f'-X {datamodel_path} -V {data_xml_dir}/Test_{topic}_0.xml -J {data_json_dir}/Test_{topic}_0.json --qos-library TMS --qos-profile {row["QoS Profile"]} --qos-file {qos_file}'],
                'apps': [f'pub-exe -P -t {topic} -y {row["Data Type"]}',
                         f'sub-exe -S -t {topic} -y {row["Data Type"]}'],
                'expected_codes': [ReturnCode.OK, ReturnCode.OK],
                'sub_check_function': tsf.sub_data_is_correct,
                'pub_check_function': tsf.pub_data_is_correct,
                'title': f'{row["PDF Heading"]} - {topic}',
                'description': f'{row["Description"]}'
            }
            test_suite_dict[f'test_{topic}_typeid_0'] = {
                'common_args': [f'--print-typeid -X {datamodel_path} -V {data_xml_dir}/Test_{topic}_0.xml -J {data_json_dir}/Test_{topic}_0.json'],
                'apps': [f'pub-exe -P -t {topic} -y {row["Data Type"]}',
                         f'sub-exe -S -t {topic} -y {row["Data Type"]}'],
                'expected_codes': [ReturnCode.OK, ReturnCode.OK],
                'sub_check_function': tsf.sub_typeid_is_correct,
                'title': f'{row["PDF Heading"]} - {topic} - check type id',
                'description': f'Check type id for the topic {topic} and type {row["Data Type"]}.'
            }
            test_suite_dict[f'test_{topic}_typeid_1'] = {
                'common_args': [f'--print-typeid -X {datamodel_path} -V {data_xml_dir}/Test_{topic}_0.xml -J {data_json_dir}/Test_{topic}_0.json --type-id-kind m'],
                'apps': [f'pub-exe -P -t {topic} -y {row["Data Type"]}',
                         f'sub-exe -S -t {topic} -y {row["Data Type"]}'],
                'expected_codes': [ReturnCode.OK, ReturnCode.OK],
                'sub_check_function': tsf.sub_typeid_is_correct,
                'title': f'{row["PDF Heading"]} - {topic} - check type id',
                'description': f'Check type id for the topic {topic} and type {row["Data Type"]}.'
            }

    return test_suite_dict
