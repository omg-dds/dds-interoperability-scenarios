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
import test_suite_functions as tsf
import test_suite_utilities as tsu


def topic_sample_indices(topic, data_json_dir, invalid_samples=False):
    topic_dir = os.path.join(data_json_dir, topic)
    search_dir = topic_dir if os.path.isdir(topic_dir) else data_json_dir
    if invalid_samples:
        pattern = re.compile(
            rf'^Test_invalid_{re.escape(topic)}_(\d+)\.json$')
    else:
        pattern = re.compile(rf'^Test_{re.escape(topic)}_(\d+)\.json$')
    return sorted(
        int(match.group(1))
        for filename in os.listdir(search_dir)
        if (match := pattern.fullmatch(filename)))


def topic_sample_path(
        data_dir, topic, sample_index, extension, invalid_samples=False):
    topic_dir = os.path.join(data_dir, topic)
    parent_dir = topic_dir if os.path.isdir(topic_dir) else data_dir
    sample_name = (f'Test_invalid_{topic}_{sample_index}'
                   if invalid_samples else f'Test_{topic}_{sample_index}')
    return os.path.join(
        parent_dir, f'{sample_name}.{extension}')


def validate_topics_have_data(csv_path, data_json_dir):
    missing_topics = []
    with open(csv_path, mode='r') as csv_file:
        for row in csv.DictReader(csv_file):
            topic = row['Topic']
            if not topic_sample_indices(topic, data_json_dir):
                missing_topics.append(topic)
    if missing_topics:
        raise FileNotFoundError(
            'validate_topics_have_data: no data files found for topics:\n'
            + '\n'.join(f'  {t}' for t in missing_topics))


def _add_valid_tests(
        test_suite, csv_path, datamodel_path, data_xml_dir, data_json_dir,
        qos_file):
    with open(csv_path, mode='r') as csv_file:
        for row in csv.DictReader(csv_file):
            topic = row['Topic']
            for sample_index in topic_sample_indices(topic, data_json_dir):
                xml_path = topic_sample_path(
                    data_xml_dir, topic, sample_index, 'xml')
                json_path = topic_sample_path(
                    data_json_dir, topic, sample_index, 'json')
                test_suite[f'Test_{topic}_{sample_index}'] = {
                    'common_args': [f'-X {datamodel_path} -V {xml_path} -J {json_path} --qos-library TMS --qos-profile {row["QoS Profile"]} --qos-file {qos_file}'],
                    'apps': [
                        f'pub-exe -P -t {topic} -y {row["Data Type"]}',
                        f'sub-exe -S -t {topic} -y {row["Data Type"]}'],
                    'expected_codes': [ReturnCode.OK, ReturnCode.OK],
                    'sub_check_function': tsf.sub_data_is_correct,
                    'pub_check_function': tsf.pub_data_is_correct,
                    'title': '',
                    'description': ''
                }

            xml_path = topic_sample_path(data_xml_dir, topic, 0, 'xml')
            json_path = topic_sample_path(data_json_dir, topic, 0, 'json')
            test_suite[f'Test_{topic}_typeid_complete'] = {
                'common_args': [f'--print-typeid -X {datamodel_path} -V {xml_path} -J {json_path} --type-id-kind c'],
                'apps': [f'pub-exe -P -t {topic} -y {row["Data Type"]}',
                         f'sub-exe -S -t {topic} -y {row["Data Type"]}'],
                'expected_codes': [ReturnCode.OK, ReturnCode.OK],
                'sub_check_function': tsf.sub_typeid_is_correct,
                'title': '',
                'description': ''
            }
            test_suite[f'Test_{topic}_typeid_minimal'] = {
                'common_args': [f'--print-typeid -X {datamodel_path} -V {xml_path} -J {json_path} --type-id-kind m'],
                'apps': [f'pub-exe -P -t {topic} -y {row["Data Type"]}',
                         f'sub-exe -S -t {topic} -y {row["Data Type"]}'],
                'expected_codes': [ReturnCode.OK, ReturnCode.OK],
                'sub_check_function': tsf.sub_typeid_is_correct,
                'title': '',
                'description': ''
            }


def _add_invalid_sample_tests(
        test_suite, csv_path, datamodel_path, data_xml_dir, data_json_dir,
        qos_file):
    with open(csv_path, mode='r') as csv_file:
        for row in csv.DictReader(csv_file):
            topic = row['Topic']
            for sample_index in topic_sample_indices(
                    topic, data_json_dir, invalid_samples=True):
                xml_path = topic_sample_path(
                    data_xml_dir, topic, sample_index, 'xml',
                    invalid_samples=True)
                json_path = topic_sample_path(
                    data_json_dir, topic, sample_index, 'json',
                    invalid_samples=True)
                test_suite[f'Test_invalid_{topic}_{sample_index}'] = {
                    'common_args': [f'-X {datamodel_path} -V {xml_path} -J {json_path} --qos-library TMS --qos-profile {row["QoS Profile"]} --qos-file {qos_file}'],
                    'apps': [
                        f'pub-exe -P -t {topic} -y {row["Data Type"]}',
                        f'sub-exe -S -t {topic} -y {row["Data Type"]}'],
                    'expected_codes': [
                        ReturnCode.DATA_NOT_CORRECT,
                        ReturnCode.DATA_NOT_RECEIVED],
                    'sub_check_function': tsf.sub_data_is_correct,
                    'pub_check_function': tsf.pub_data_is_correct,
                    'title': '',
                    'description': ''
                }


def _add_appendable_tests(
        test_suite, csv_path, original_datamodel_path,
        appendable_datamodel_path, original_data_xml_dir,
        original_data_json_dir, appendable_data_xml_dir,
        appendable_data_json_dir, qos_file):
    with open(csv_path, mode='r') as csv_file:
        for row in csv.DictReader(csv_file):
            topic = row['Topic']
            for sample_index in topic_sample_indices(
                    topic, appendable_data_json_dir):
                appendable_xml = topic_sample_path(
                    appendable_data_xml_dir, topic, sample_index, 'xml')
                appendable_json = topic_sample_path(
                    appendable_data_json_dir, topic, sample_index, 'json')
                original_xml = topic_sample_path(
                    original_data_xml_dir, topic, sample_index, 'xml')
                original_json = topic_sample_path(
                    original_data_json_dir, topic, sample_index, 'json')
                for path in (original_xml, original_json):
                    if not os.path.isfile(path):
                        raise FileNotFoundError(
                            f'No original sample matching '
                            f'{appendable_json}: {path}')

                qos_args = (f'--qos-library TMS --qos-profile '
                            f'{row["QoS Profile"]} --qos-file {qos_file}')
                test_suite[f'Test_appendable_{topic}_{sample_index}'] = {
                    'apps': [
                        (f'pub-exe -P -t {topic} -y {row["Data Type"]} '
                         f'-X {appendable_datamodel_path} '
                         f'-V {appendable_xml} -J {appendable_json} '
                         f'--expected-echo-xml {original_xml} '
                         f'--expected-echo-json {original_json} {qos_args}'),
                        (f'sub-exe -S -t {topic} -y {row["Data Type"]} '
                         f'-X {original_datamodel_path} -V {original_xml} '
                         f'-J {original_json} {qos_args}')],
                    'expected_codes': [ReturnCode.OK, ReturnCode.OK],
                    'sub_check_function': tsf.sub_data_is_correct,
                    'pub_check_function': tsf.pub_data_is_correct,
                    'title': '',
                    'description': ''
                }
def tms_create_test_suite_from_csv(
        csv_path, datamodel_path, data_xml_dir, data_json_dir, qos_file,
        invalid_data_xml_dir=None, invalid_data_json_dir=None,
        appendable_datamodel_path=None, appendable_data_xml_dir=None,
        appendable_data_json_dir=None, appendable_original_data_xml_dir=None,
        appendable_original_data_json_dir=None):
    tsu.validate_data_files(data_xml_dir, data_json_dir)
    validate_topics_have_data(csv_path, data_json_dir)

    test_suite = {}
    _add_valid_tests(
        test_suite, csv_path, datamodel_path, data_xml_dir, data_json_dir,
        qos_file)

    if invalid_data_json_dir is not None:
        tsu.validate_data_files(
            invalid_data_xml_dir, invalid_data_json_dir)
        _add_invalid_sample_tests(
            test_suite, csv_path, datamodel_path, invalid_data_xml_dir,
            invalid_data_json_dir, qos_file)

    if appendable_datamodel_path is not None:
        tsu.validate_data_files(
            appendable_data_xml_dir, appendable_data_json_dir)
        validate_topics_have_data(csv_path, appendable_data_json_dir)
        _add_appendable_tests(
            test_suite, csv_path, datamodel_path,
            appendable_datamodel_path, appendable_original_data_xml_dir,
            appendable_original_data_json_dir, appendable_data_xml_dir,
            appendable_data_json_dir, qos_file)

    return test_suite
