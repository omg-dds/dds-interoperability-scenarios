#################################################################
# Use and redistribution is source and binary forms is permitted
# subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
# at the following URL:
#
# https://github.com/omg-dds/dds-rtps/blob/master/LICENSE.md
#
#################################################################

from rtps_test_utilities import ReturnCode
import re
import pexpect
import queue
import time

def sub_data_is_correct(child_sub, publisher_typeid_queue, timeout):
    """
    This function tests whether the subscriber application receives the correct
    data. If the subscriber application receives the correct data, it will print
    "Received sample is the same as loaded".

    child_sub: child program generated with pexpect
    publisher_typeid_queue: not used
    timeout: time pexpect waits until it matches a pattern
    """

    # At this point, the subscriber app has already received one sample
    # Check deadline requested missed
    index = child_sub.expect([
            'Received sample is the same as loaded', # index = 0
            pexpect.TIMEOUT # index = 1
        ],
        timeout)
    if index == 0:
        return ReturnCode.OK
    else:
        return ReturnCode.DATA_NOT_CORRECT

def sub_typeid_is_correct(child_sub, publisher_typeid_queue, timeout):
    """
    This function tests whether the subscriber application receives the correct
    data. If the subscriber application receives the correct data, it will print
    "Received sample is the same as loaded".

    child_sub: child program generated with pexpect
    publisher_typeid_queue: not used
    timeout: time pexpect waits until it matches a pattern
    """

    typeid = None

    # At this point, the subscriber app has already received one sample
    # Check deadline requested missed
    index = child_sub.expect([
            r'Type Object V[1|2]([^\n]*)\n', # index = 0
            pexpect.TIMEOUT, # index = 1
            pexpect.EOF # index = 2
        ],
        timeout)
    if index == 0:
        sub_string = re.search(r'Type Object V([1|2])',
                child_sub.before + child_sub.after)
        if sub_string is not None and sub_string.group(1) == '1':
            typeid_sub_string = re.search(r'Type Object V1 - Type ID: (\w+)',
                child_sub.before + child_sub.after)
            typeid = typeid_sub_string.group(1) if typeid_sub_string is not None else None
        elif sub_string is not None and sub_string.group(1) == '2':
            typeid_sub_string = re.search(r'Type Object V2 - (Complete|Minimal) Equivalence Hash: (\w+)',
                child_sub.before + child_sub.after)
            typeid = typeid_sub_string.group(2) if typeid_sub_string is not None else None
            typeid_kind = typeid_sub_string.group(1) if typeid_sub_string is not None else None
            # typeid_kind is None only if typeid is None

        if typeid is not None:
            try:
                publisher_typeid = publisher_typeid_queue[0].get(block=True, timeout=timeout)
            except queue.Empty:
                return ReturnCode.DATA_NOT_CORRECT
            # check that publisher_typeid_queue contains the same typeid
            if re.sub(r'^[MC]_', '', publisher_typeid) == re.sub(r'^[MC]_', '', typeid):
                if sub_string.group(1) == '1':
                    print(f'Subscriber received correct typeid v1: {typeid}')
                else:
                    print(f'Subscriber received correct typeid v2 ({typeid_kind}): {typeid}')
                return ReturnCode.OK
            else:
                return ReturnCode.DATA_NOT_CORRECT
    else:
        return ReturnCode.DATA_NOT_CORRECT

def pub_data_is_correct(child_pub, publisher_typeid_queue, timeout):
    """
    This function tests whether the publisher application with an echo test
    receives the correct data. If the publisher application receives the correct
    data, it will print "Echoed sample is the same as published".

    child_pub: child program generated with pexpect
    publisher_typeid_queue: not used
    timeout: time pexpect waits until it matches a pattern
    """

    # At this point, the publisher app has already received one sample
    # Check deadline requested missed
    index = child_pub.expect([
            'Echoed sample is the same as published', # index = 0
            pexpect.TIMEOUT # index = 1
        ],
        timeout)
    if index == 0:
        return ReturnCode.OK
    else:
        return ReturnCode.DATA_NOT_CORRECT
