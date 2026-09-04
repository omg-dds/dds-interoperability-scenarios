/****************************************************************
 * Use and redistribution is source and binary forms is permitted
 * subject to the OMG-DDS INTEROPERABILITY TESTING LICENSE found
 * at the following URL:
 *
 * https://github.com/omg-dds/dds-interoperability-scenarios/blob/main/LICENSE.md
 */
/****************************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <ctype.h>
#include <time.h>
#include <signal.h>
#include <string.h>
#include <stdarg.h>
#include <getopt.h>
#include <iostream>

#if defined(RTI_CONNEXT_DDS)
#include "variant_rti_connext_dds.h"
#elif defined(TWINOAKS_COREDX)
#include "variant_toc_coredx_dds.hh"
#elif defined(OPENDDS)
#include "variant_opendds.h"
#else
#error "Must define the DDS vendor"
#endif

#ifndef STRING_IN
#define STRING_IN
#endif
#ifndef STRING_INOUT
#define STRING_INOUT
#endif
#ifndef NAME_ACCESSOR
#define NAME_ACCESSOR
#endif
#ifndef LISTENER_STATUS_MASK_NONE
#define LISTENER_STATUS_MASK_NONE 0
#endif
#ifndef SECONDS_FIELD_NAME
#define SECONDS_FIELD_NAME sec
#endif
#ifndef FIELD_ACCESSOR
#define FIELD_ACCESSOR
#endif
#ifndef GET_TOPIC_DESCRIPTION
#define GET_TOPIC_DESCRIPTION(dr) dr->get_topicdescription()
#endif
#ifndef ADD_PARTITION
#define ADD_PARTITION(field, value) StringSeq_push(field.name, value)
#endif

using namespace DDS;

#define ERROR_PARSING_ARGUMENTS 1
#define ERROR_INITIALIZING 2
#define ERROR_RUNNING 3

/*************************************************************/
int  all_done  = 0;
/*************************************************************/
void
handle_sig(int sig)
{
  if (sig == SIGINT) {
    all_done = 1;
  }
}

/*************************************************************/
int
install_sig_handlers()
{
  struct sigaction int_action;
  int_action.sa_handler = handle_sig;
  sigemptyset(&int_action.sa_mask);
  sigaddset(&int_action.sa_mask, SIGINT);
  int_action.sa_flags     = 0;
  sigaction(SIGINT,  &int_action, NULL);
  return 0;
}

enum Verbosity
  {
    ERROR=1,
    DEBUG=2,
  };

class QosUtils {
public:
  static std::string to_string(ReliabilityQosPolicyKind reliability_value)
  {
    if (reliability_value == BEST_EFFORT_RELIABILITY_QOS){
      return "BEST_EFFORT";
    } else if (reliability_value == RELIABLE_RELIABILITY_QOS){
      return "RELIABLE";
    }
    return "Error stringifying Reliability kind.";
  }

  static std::string to_string(DurabilityQosPolicyKind durability_value)
  {
    if ( durability_value == VOLATILE_DURABILITY_QOS){
      return "VOLATILE";
    } else if (durability_value == TRANSIENT_LOCAL_DURABILITY_QOS){
      return "TRANSIENT_LOCAL";
    } else if (durability_value == TRANSIENT_DURABILITY_QOS){
      return "TRANSIENT";
    } else if (durability_value == PERSISTENT_DURABILITY_QOS){
      return "PERSISTENT";
    }
    return "Error stringifying Durability kind.";
  }

  static std::string to_string(DataRepresentationId_t data_representation_value)
  {
    if (data_representation_value == XCDR_DATA_REPRESENTATION){
      return "XCDR";
    } else if (data_representation_value == XCDR2_DATA_REPRESENTATION){
      return "XCDR2";
    }
    return "Error stringifying DataRepresentation.";
  }

  static std::string to_string(Verbosity verbosity_value)
  {
    switch (verbosity_value)
      {
      case ERROR:
        return "ERROR";
        break;

      case DEBUG:
        return "DEBUG";
        break;

      default:
        break;
      }
    return "Error stringifying verbosity.";
  }

  static std::string to_string(OwnershipQosPolicyKind ownership_kind_value)
  {
    if (ownership_kind_value == SHARED_OWNERSHIP_QOS){
      return "SHARED";
    } else if (ownership_kind_value == EXCLUSIVE_OWNERSHIP_QOS){
      return "EXCLUSIVE";
    }
    return "Error stringifying Ownership kind.";
  }

  static std::string to_string(HistoryQosPolicyKind history_kind_value)
  {
    if (history_kind_value == KEEP_ALL_HISTORY_QOS){
      return "KEEP_ALL";
    } else if (history_kind_value == KEEP_LAST_HISTORY_QOS){
      return "KEEP_LAST";
    }
    return "Error stringifying History kind.";
  }

  static std::string to_string(TypeConsistencyKind consistency_kind_value )
  {
    if (consistency_kind_value == DISALLOW_TYPE_COERCION){
      return "DISALLOW_TYPE_COERCION";
    } else if (consistency_kind_value == ALLOW_TYPE_COERCION){
      return "ALLOW_TYPE_COERCION";
    }
#if defined (RTI_CONNEXT_DDS)
    else if (consistency_kind_value == AUTO_TYPE_COERCION) {
      return "AUTO_TYPE_COERCION";
    }
#endif
    return "Error stringifying TypeConsistency kind.";
  }
};

class Logger{
public:
  Logger(enum Verbosity v)
  {
    verbosity_ = v;
  }

  void verbosity(enum Verbosity v)
  {
    verbosity_ = v;
  }

  enum Verbosity verbosity()
  {
    return verbosity_;
  }

  void log_message(std::string message, enum Verbosity level_verbosity)
  {
    if (level_verbosity <= verbosity_) {
      std::cout << message << std::endl;
    }
  }

private:
  enum Verbosity verbosity_;
};

/*************************************************************/
Logger logger(ERROR);


/*************************************************************/

#define OPT_FORCE_TYPE_VALIDATION    0x1000
#define OPT_CHECK_MEMBER_NAMES       0x1001
#define OPT_CHECK_SEQUENCE_BOUNDS    0x1002
#define OPT_CHECK_STRING_BOUNDS      0x1003
#define OPT_PREVENT_TYPE_WIDENING    0x1004
#define OPT_ALLOW_TYPE_COERCION      0x1005
#define OPT_DISABLE_TYPE_INFO        0x1006
#define OPT_TYPE_OBJECT_VERSION      0x1007
#define OPT_PRINT_TYPEID             0x1008
#define OPT_QOS_LIBRARY              0x1009
#define OPT_QOS_PROFILE              0x100A
#define OPT_QOS_FILE                 0x100B
#define OPT_TYPE_ID_KIND             0x100C
#define OPT_EXPECTED_ECHO_JSON       0x100D
#define OPT_EXPECTED_ECHO_XML        0x100E

static struct option long_opts[] =
  {
    { "help",                  no_argument, NULL, 'h'    },
    { "force-type-validation", required_argument, NULL, OPT_FORCE_TYPE_VALIDATION  },
    { "ignore-member-names",   required_argument, NULL, OPT_CHECK_MEMBER_NAMES     },
    { "ignore-seq-bounds",     required_argument, NULL, OPT_CHECK_SEQUENCE_BOUNDS  },
    { "ignore-str-bounds",     required_argument, NULL, OPT_CHECK_STRING_BOUNDS    },
    { "prevent-type-widening", required_argument, NULL, OPT_PREVENT_TYPE_WIDENING  },
    { "allow-type-coercion",   required_argument, NULL, OPT_ALLOW_TYPE_COERCION    },
    { "disable-type-info",     no_argument,       NULL, OPT_DISABLE_TYPE_INFO      },
    { "type-object-version",   required_argument, NULL, OPT_TYPE_OBJECT_VERSION    },
    { "print-typeid",          no_argument,       NULL, OPT_PRINT_TYPEID           },
    { "type-id-kind",          required_argument, NULL, OPT_TYPE_ID_KIND           },
    { "qos-library",           required_argument, NULL, OPT_QOS_LIBRARY            },
    { "qos-profile",           required_argument, NULL, OPT_QOS_PROFILE            },
    { "qos-file",              required_argument, NULL, OPT_QOS_FILE               },
    { "expected-echo-json",    required_argument, NULL, OPT_EXPECTED_ECHO_JSON     },
    { "expected-echo-xml",     required_argument, NULL, OPT_EXPECTED_ECHO_XML      },
    { NULL, 0, NULL, 0 }
  };


/*************************************************************/
class TestOptions {
public:
  DomainId_t                     domain_id;
  ReliabilityQosPolicyKind       reliability_kind;
  DurabilityQosPolicyKind        durability_kind;
  DataRepresentationId_t         data_representation;
  int                            history_depth;
  int                            ownership_strength;

  DDS::TypeConsistencyEnforcementQosPolicy type_consistency;

  char               *topic_name;
  char               *type_name;
  char               *types_uri;   /* xml file of defined types */

  char               *xml_data_uri;    /* xml file of data sample */
  char               *json_data_uri;    /* json file of data sample */
  char               *expected_echo_json_uri;
  char               *expected_echo_xml_uri;

  char               *partition;

  bool                publish;
  bool                subscribe;

  int                 timebasedfilter_interval;
  int                 deadline_interval;

  bool                print_samples;

  bool                disable_type_info;

  int                 type_object_version;
  bool                type_id_minimal;
  bool                print_typeid;

  char                *qos_library;
  char                *qos_profile;
  char                *qos_file;


public:
  //-------------------------------------------------------------
  TestOptions()
  {
    domain_id           = 0;
    reliability_kind    = RELIABLE_RELIABILITY_QOS;
    durability_kind     = VOLATILE_DURABILITY_QOS;
    data_representation = XCDR_DATA_REPRESENTATION;
    history_depth       = -1;      /* means default */
    ownership_strength  = -1;      /* means shared */

    type_consistency.force_type_validation  = DDS_BOOLEAN_FALSE;
    type_consistency.ignore_member_names    = DDS_BOOLEAN_TRUE;
    type_consistency.ignore_sequence_bounds = DDS_BOOLEAN_TRUE;
    type_consistency.ignore_string_bounds   = DDS_BOOLEAN_TRUE;
    type_consistency.prevent_type_widening  = DDS_BOOLEAN_FALSE;
    type_consistency.kind                   = ALLOW_TYPE_COERCION;
#if defined (RTI_CONNEXT_DDS)
    type_consistency.ignore_enum_literal_names =
            TypeConsistency_get_default().ignore_enum_literal_names;
#endif

    topic_name         = NULL;
    type_name          = NULL;
    partition          = NULL;
    types_uri          = NULL;
    xml_data_uri           = NULL;
    json_data_uri           = NULL;
    expected_echo_json_uri  = NULL;
    expected_echo_xml_uri   = NULL;

    publish            = false;
    subscribe          = false;

    timebasedfilter_interval = 0; /* off */
    deadline_interval        = 0; /* off */

    print_samples = false;

    disable_type_info = false;
    type_object_version = 2;
    type_id_minimal = false;
    print_typeid = false;

    qos_library = NULL;
    qos_profile = NULL;
    qos_file    = NULL;
  }

  //-------------------------------------------------------------
  ~TestOptions()
  {
    if (topic_name)       free(topic_name);
    if (type_name)        free(type_name);
    if (types_uri)        free(types_uri);
    if (xml_data_uri)     free(xml_data_uri);
    if (json_data_uri)    free(json_data_uri);
    if (expected_echo_json_uri) free(expected_echo_json_uri);
    if (expected_echo_xml_uri) free(expected_echo_xml_uri);
    if (partition)        free(partition);
    if (qos_library)      free(qos_library);
    if (qos_profile)      free(qos_profile);
    if (qos_file)         free(qos_file);
  }

  //-------------------------------------------------------------
  void print_usage( const char *prog )
  {
    printf("%s: \n", prog);
    printf("   -d <int>        : domain id (default: 0)\n");
    printf("   -b              : BEST_EFFORT reliability\n");
    printf("   -r              : RELIABLE reliability\n");
    printf("   -k <depth>      : keep history depth [0: KEEP_ALL]\n");
    printf("   -f <interval>   : set a 'deadline' with interval (seconds) [0: OFF]\n");
    printf("   -i <interval>   : apply 'time based filter' with interval (seconds) [0: OFF]\n");
    printf("   -s <int>        : set ownership strength [-1: SHARED]\n");
    printf("   -t <topic_name> : set the topic name\n");
    printf("   -y <type_name>  : set the type name\n");
    printf("   -p <partition>  : set a 'partition' string\n");
    printf("   -D [v|l|t|p]    : set durability [v: VOLATILE,  l: TRANSIENT_LOCAL]\n");
    printf("                                     t: TRANSIENT, p: PERSISTENT]\n");
    printf("   -P              : publish samples\n");
    printf("   -S              : subscribe samples\n");
    printf("   -x [1|2]        : set data representation [1: XCDR, 2: XCDR2]\n");
    printf("   -X <types_uri>  : xml file with type definitions\n");
    printf("   -V <xml_data_uri> : xml file with data sample values. XML and JSON may be\n");
    printf("                       provided, the app is in charge of using what it needs\n");
    printf("   -J <json_data_uri> : json file with data sample values. XML and JSON may be\n");
    printf("                        provided, the app is in charge of using what it needs\n");
    printf("   --expected-echo-json: JSON sample expected when validating echoed data.\n");
    printf("                         Defaults to -J if no expected sample is provided.\n");
    printf("   --expected-echo-xml: XML sample expected when validating echoed data.\n");
    printf("                        Defaults to -V if no expected sample is provided.\n");
    printf("   -w              : print samples\n");
    printf("   --force-type-validation [t|f|d]: enable, disable or default value for\n");
    printf("                                 type_consistency.force_type_validation\n");
    printf("   --ignore-member-names [t|f|d]: enable, disable or default value for\n");
    printf("                                 type_consistency.ignore_member_names\n");
    printf("   --ignore-seq-bounds [t|f|d]: enable, disable or default value for\n");
    printf("                                 type_consistency.ignore_sequence_bounds\n");
    printf("   --ignore-str-bounds [t|f|d]: enable, disable or default value for\n");
    printf("                                 type_consistency.ignore_string_bounds\n");
    printf("   --prevent-type-widening [t|f|d]: enable, disable or default value for\n");
    printf("                                 type_consistency.prevent_type_widening\n");
    printf("   --allow-type-coercion [t|f|d]: enable, disable type coercion or default\n");
    printf("                                 value for type_consistency.kind\n");
    printf("   --disable-type-info: disable sending the type info for type\n");
    printf("                        assignability\n");
    printf("   --type-object-version [1|2]: set the Type Object version to use.\n");
    printf("                                Default: 2.\n");
    printf("   --print-typeid: print typeid (TypeObjectV1) or equivalence hash ");
    printf("                   (TypeObjectV2)\n");
    printf("   --type-id-kind [m|c]: minimal or complete set the type id to print\n");
    printf("                         Only applicable with TypeObjectV2.\n");
    printf("                         Default: complete.\n");
    printf("   --qos-file: path to a QoS XML file to load.\n");
    printf("   --qos-library: name of the QoS library (required with --qos-profile).\n");
    printf("   --qos-profile: name of the QoS profile (required with --qos-library).\n");
    printf("                  Qos library and Qos profile must be provided together to\n");
    printf("                  use a custom QoS profile.\n");
    printf("   -v [e|d]        : set log message verbosity [e: ERROR, d: DEBUG]\n");
  }

  //-------------------------------------------------------------
  bool validate() {
    if (topic_name == NULL) {
      logger.log_message("topic name unspecified [-t], using \"test\" by default", Verbosity::ERROR);
      return false;
    }
    if (type_name == NULL) {
      logger.log_message("please specify type name [-y]", Verbosity::ERROR);
      return false;
    }
    if ( (!publish) && (!subscribe) ) {
      logger.log_message("please specify publish [-P] or subscribe [-S]", Verbosity::ERROR);
      return false;
    }
    if ( publish && subscribe ) {
      logger.log_message("please specify only one of: publish [-P] or subscribe [-S]", Verbosity::ERROR);
      return false;
    }
#if 0   /* allow publishing an empty, unpopulated sample */
    if ( xml_data_uri == NULL && json_data_uri == NULL ) {
      logger.log_message("please provide the data either in XML [-V] or JSON [-J]", Verbosity::ERROR);
      return false;
    }
#endif
    if ( types_uri == NULL ) {
      logger.log_message("please provide the types in XML [-X]", Verbosity::ERROR);
      return false;
    }
    if ( type_consistency.kind != ALLOW_TYPE_COERCION
            && type_consistency.ignore_sequence_bounds == DDS_BOOLEAN_TRUE
            && type_consistency.ignore_string_bounds == DDS_BOOLEAN_TRUE
            && type_consistency.ignore_member_names == DDS_BOOLEAN_TRUE
            && type_consistency.prevent_type_widening == DDS_BOOLEAN_TRUE ) {
      logger.log_message("warning: prevent_type_widening, ignore_sequence_bounds, "
            "ignore_string_bounds, and ignore_member_names only apply when the "
            "type consistency kind is ALLOW_TYPE_COERCION", Verbosity::ERROR);
    }

    if ((qos_library == NULL) != (qos_profile == NULL)) {
        logger.log_message("error: qos_library or qos_profile not provided. They "
            "both should be either present or not.", Verbosity::ERROR);
        return false;
    }

    if (type_id_minimal && type_object_version != 2) {
        logger.log_message("warning: --type-id-kind is only applicable with "
            "--type-object-version 2. It will be ignored.", Verbosity::ERROR);
    }

    return true;
  }


  //-------------------------------------------------------------
  bool parse(int argc, char *argv[])
  {
    int opt;
    bool parse_ok = true;
    // double d;
    while ((opt = getopt_long(argc, argv,
                              "hbrd:D:f:i:k:p:s:x:X:t:v:V:J:wy:PS",
                              long_opts, NULL)) != -1)
      {
        switch (opt)
          {
          case 'v':
            {
              if (optarg[0] != '\0')
                {
                  switch (optarg[0])
                    {
                    case 'd':
                      {
                        logger.verbosity(DEBUG);
                        break;
                      }
                    case 'e':
                      {
                        logger.verbosity(ERROR);
                        break;
                      }
                    default:
                      {
                        logger.log_message("unrecognized value for verbosity "
                                           + std::string(1, optarg[0]),
                                           Verbosity::ERROR);
                        parse_ok = false;
                      }
                    }
                }
              break;
            }
          case 'w':
            {
              print_samples = true;
              break;
            }
          case 'b':
            {
              reliability_kind = BEST_EFFORT_RELIABILITY_QOS;
              break;
            }
          case 'd':
            {
              int converted_param = sscanf(optarg, "%d", &domain_id);
              if (converted_param == 0) {
                logger.log_message("unrecognized value for domain_id "
                                   + std::string(1, optarg[0]),
                                   Verbosity::ERROR);
                parse_ok = false;
              }
              else if (domain_id < 0) {
                logger.log_message("incorrect value for domain_id "
                                   + std::to_string(domain_id),
                                   Verbosity::ERROR);
                parse_ok = false;
              }
              break;
            }
          case 'D':
            {
              if (optarg[0] != '\0')
                {
                  switch (optarg[0])
                    {
                    case 'v':
                      {
                        durability_kind = VOLATILE_DURABILITY_QOS;
                        break;
                      }
                    case 'l':
                      {
                        durability_kind = TRANSIENT_LOCAL_DURABILITY_QOS;
                        break;
                      }
                    case 't':
                      {
                        durability_kind = TRANSIENT_DURABILITY_QOS;
                        break;
                      }
                    case 'p':
                      {
                        durability_kind = PERSISTENT_DURABILITY_QOS;
                        break;
                      }
                    default:
                      {
                        logger.log_message("unrecognized value for durability "
                                           + std::string(1, optarg[0]),
                                           Verbosity::ERROR);
                        parse_ok = false;
                      }
                    }
                }
              break;
            }
          case 'i':
            {
              int converted_param = sscanf(optarg, "%d", &timebasedfilter_interval);
              if (converted_param == 0) {
                logger.log_message("unrecognized value for timebasedfilter_interval "
                                   + std::string(1, optarg[0]),
                                   Verbosity::ERROR);
                parse_ok = false;
              }
              else if (timebasedfilter_interval < 0) {
                logger.log_message("incorrect value for timebasedfilter_interval "
                                   + std::to_string(timebasedfilter_interval),
                                   Verbosity::ERROR);
                parse_ok = false;
              }
              break;
            }
          case 'f':
            {
              int converted_param = sscanf(optarg, "%d", &deadline_interval);
              if (converted_param == 0) {
                logger.log_message("unrecognized value for deadline_interval "
                                   + std::string(1, optarg[0]),
                                   Verbosity::ERROR);
                parse_ok = false;
              } else if (deadline_interval < 0) {
                logger.log_message("incorrect value for deadline_interval "
                                   + std::to_string(deadline_interval),
                                   Verbosity::ERROR);
                parse_ok = false;
              }
              break;
            }
          case 'k':
            {
              int converted_param = sscanf(optarg, "%d", &history_depth);
              if (converted_param == 0){
                logger.log_message("unrecognized value for history_depth "
                                   + std::string(1, optarg[0]),
                                   Verbosity::ERROR);
                parse_ok = false;
              } else if (history_depth < 0) {
                logger.log_message("incorrect value for history_depth "
                                   + std::to_string(history_depth),
                                   Verbosity::ERROR);
                parse_ok = false;
              }
              break;
            }
          case 'p':
            {
              partition = strdup(optarg);
              break;
            }
          case 'r':
            {
              reliability_kind = RELIABLE_RELIABILITY_QOS;
              break;
            }
          case 's':
            {
              int converted_param = sscanf(optarg, "%d", &ownership_strength);
              if (converted_param == 0){
                logger.log_message("unrecognized value for ownership_strength "
                                   + std::string(1, optarg[0]),
                                   Verbosity::ERROR);
                parse_ok = false;
              } else if (ownership_strength < -1) {
                logger.log_message("incorrect value for ownership_strength "
                                   + std::to_string(ownership_strength),
                                   Verbosity::ERROR);
                parse_ok = false;
              }
              break;
            }
          case 't':
            {
              topic_name = strdup(optarg);
              break;
            }
          case 'P':
            {
              publish = true;
              break;
            }
          case 'S':
            {
              subscribe = true;
              break;
            }
          case 'x':
            {
              if (optarg[0] != '\0')
                {
                  switch (optarg[0])
                    {
                    case '1':
                      {
                        data_representation = XCDR_DATA_REPRESENTATION;
                        break;
                      }
                    case '2':
                      {
                        data_representation = XCDR2_DATA_REPRESENTATION;
                        break;
                      }
                    default:
                      {
                        logger.log_message("unrecognized value for data representation "
                                           + std::string(1, optarg[0]),
                                           Verbosity::ERROR);
                        parse_ok = false;
                      }
                    }
                }
              break;
            }
          case 'X':
            {
              types_uri = strdup(optarg);
              break;
            }
          case 'y':
            {
              type_name = strdup(optarg);
              break;
            }
          case 'V':
            {
              xml_data_uri = strdup(optarg);
              break;
            }
          case 'J':
            {
              json_data_uri = strdup(optarg);
              break;
            }
          case OPT_FORCE_TYPE_VALIDATION:
            if (optarg[0] != '\0') {
                switch (optarg[0]) {
                case 't':
                    type_consistency.force_type_validation = DDS_BOOLEAN_TRUE;
                    break;
                case 'f':
                    type_consistency.force_type_validation = DDS_BOOLEAN_FALSE;
                    break;
                case 'd':
                    type_consistency.force_type_validation =
                            TypeConsistency_get_default().force_type_validation;
                    break;
                default:
                    logger.log_message("unrecognized value for type_consistency."
                            "force_type_validation"
                            + std::string(1, optarg[0]),
                            Verbosity::ERROR);
                    parse_ok = false;
                    break;
                }
            }
            break;

          case OPT_CHECK_MEMBER_NAMES:
            if (optarg[0] != '\0') {
                switch (optarg[0]) {
                case 't':
                    type_consistency.ignore_member_names = DDS_BOOLEAN_TRUE;
                    break;
                case 'f':
                    type_consistency.ignore_member_names = DDS_BOOLEAN_FALSE;
                    break;
                case 'd':
                    type_consistency.ignore_member_names =
                            TypeConsistency_get_default().ignore_member_names;
                    break;
                default:
                    logger.log_message("unrecognized value for type_consistency."
                            "ignore_member_names"
                            + std::string(1, optarg[0]),
                            Verbosity::ERROR);
                    parse_ok = false;
                    break;
                }
            }
            break;

          case OPT_CHECK_SEQUENCE_BOUNDS:
            if (optarg[0] != '\0') {
                switch (optarg[0]) {
                case 't':
                    type_consistency.ignore_sequence_bounds = DDS_BOOLEAN_TRUE;
                    break;
                case 'f':
                    type_consistency.ignore_sequence_bounds = DDS_BOOLEAN_FALSE;
                    break;
                case 'd':
                    type_consistency.ignore_sequence_bounds =
                            TypeConsistency_get_default().ignore_sequence_bounds;
                    break;
                default:
                    logger.log_message("unrecognized value for type_consistency."
                            "ignore_sequence_bounds"
                            + std::string(1, optarg[0]),
                            Verbosity::ERROR);
                    parse_ok = false;
                    break;
                }
            }
            break;

          case OPT_CHECK_STRING_BOUNDS:
            if (optarg[0] != '\0') {
                switch (optarg[0]) {
                case 't':
                    type_consistency.ignore_string_bounds = DDS_BOOLEAN_TRUE;
                    break;
                case 'f':
                    type_consistency.ignore_string_bounds = DDS_BOOLEAN_FALSE;
                    break;
                case 'd':
                    type_consistency.ignore_string_bounds =
                            TypeConsistency_get_default().ignore_string_bounds;
                    break;
                default:
                    logger.log_message("unrecognized value for type_consistency."
                            "ignore_string_bounds"
                            + std::string(1, optarg[0]),
                            Verbosity::ERROR);
                    parse_ok = false;
                    break;
                }
            }
            break;

          case OPT_PREVENT_TYPE_WIDENING:
            if (optarg[0] != '\0') {
                switch (optarg[0]) {
                case 't':
                    type_consistency.prevent_type_widening = DDS_BOOLEAN_TRUE;
                    break;
                case 'f':
                    type_consistency.prevent_type_widening = DDS_BOOLEAN_FALSE;
                    break;
                case 'd':
                    type_consistency.prevent_type_widening =
                            TypeConsistency_get_default().prevent_type_widening;
                    break;
                default:
                    logger.log_message("unrecognized value for type_consistency."
                            "prevent_type_widening"
                            + std::string(1, optarg[0]),
                            Verbosity::ERROR);
                    parse_ok = false;
                    break;
                }
            }
            break;

          case OPT_ALLOW_TYPE_COERCION:
            if (optarg[0] != '\0') {
                switch (optarg[0]) {
                case 't':
                    type_consistency.kind = ALLOW_TYPE_COERCION;
                    break;
                case 'f':
                    type_consistency.kind = DISALLOW_TYPE_COERCION;
                    break;
                case 'd':
                    type_consistency.kind =
                            TypeConsistency_get_default().kind;
                    break;
                default:
                    logger.log_message("unrecognized value for type_consistency."
                            "kind"
                            + std::string(1, optarg[0]),
                            Verbosity::ERROR);
                    parse_ok = false;
                    break;
                }
            }
            break;

          case OPT_DISABLE_TYPE_INFO:
            disable_type_info = true;
            break;

          case OPT_TYPE_OBJECT_VERSION:
            if (optarg[0] != '\0') {
            switch (optarg[0]) {
                case '1':
                    type_object_version = 1;
                    break;
                case '2':
                    type_object_version = 2;
                    break;
                default:
                    logger.log_message("unrecognized value for type object version "
                            + std::string(1, optarg[0]),
                            Verbosity::ERROR);
                    parse_ok = false;
                    break;
                }
            }
          break;

          case OPT_PRINT_TYPEID:
            print_typeid = true;
            break;

          case OPT_TYPE_ID_KIND:
            if (optarg[0] != '\0') {
                switch (optarg[0]) {
                case 'm':
                    type_id_minimal = true;
                    break;
                case 'c':
                    type_id_minimal = false;
                    break;
                default:
                    logger.log_message("unrecognized value for type-id-kind: "
                            + std::string(1, optarg[0]) + ". Use 'm' (minimal) "
                            "or 'c' (complete).",
                            Verbosity::ERROR);
                    parse_ok = false;
                    break;
                }
            }
            break;

          case OPT_QOS_LIBRARY:
            qos_library = strdup(optarg);
            break;

          case OPT_QOS_PROFILE:
            qos_profile = strdup(optarg);
            break;

          case OPT_QOS_FILE:
            qos_file = strdup(optarg);
            break;

          case OPT_EXPECTED_ECHO_JSON:
            expected_echo_json_uri = strdup(optarg);
            break;

          case OPT_EXPECTED_ECHO_XML:
            expected_echo_xml_uri = strdup(optarg);
            break;

          case 'h':
            {
              print_usage(argv[0]);
              exit(0);
              break;
            }
          case '?':
            {
              parse_ok = false;
              break;
            }
          }

      }

    if ( parse_ok ) {
      if ( topic_name == NULL ) {
        topic_name = strdup( "test" ); /* default.. */
      }
      parse_ok = validate();
    }
    if ( !parse_ok ) {
      print_usage(argv[0]);
    } else {
        std::string app_kind = publish ? "publisher" : "subscriber";
        logger.log_message("Test Options: "
                "\n    This application is a " + app_kind +
                "\n    DomainId = " + std::to_string(domain_id) +
                "\n    DataRepresentation = " + QosUtils::to_string(data_representation) +
                "\n    Type consistency kind = " + QosUtils::to_string(type_consistency.kind) +
                "\n    Disable type info = " + std::to_string(disable_type_info) +
                "\n    TypeObject version = " + std::to_string(type_object_version) +
                "\n    TypeId representation = " + (type_id_minimal ? "minimal" : "complete") +
                "\n    Print TypeId = " + std::to_string(print_typeid) +
                "\n    Verbosity = " + QosUtils::to_string(logger.verbosity()) +
                "\n    Qos File = " + (qos_file ? std::string(qos_file) : "(none)"),

            Verbosity::DEBUG);
        if (qos_library == NULL && qos_profile == NULL) {
            logger.log_message(
                    "\n    ReliabilityKind = " + QosUtils::to_string(reliability_kind) +
                    "\n    DurabilityKind = " + QosUtils::to_string(durability_kind) +
                    "\n    HistoryDepth = " + std::to_string(history_depth) +
                    "\n    OwnershipStrength = " + std::to_string(ownership_strength) +
                    "\n    TimeBasedFilterInterval = " + std::to_string(timebasedfilter_interval) +
                    "\n    DeadlineInterval = " + std::to_string(deadline_interval),
            Verbosity::DEBUG);
        } else {
            logger.log_message(
                "\n    Qos Library = " + std::string(qos_library) +
                "\n    Qos Profile = " + std::string(qos_profile),
            Verbosity::DEBUG);
        }
        if (!publish) {
            logger.log_message(
                    "\n    Force type validation = " + std::to_string(type_consistency.force_type_validation) +
                    "\n    Ignore member names = " + std::to_string(type_consistency.ignore_member_names) +
                    "\n    Ignore sequence bounds = " + std::to_string(type_consistency.ignore_sequence_bounds) +
                    "\n    Ignore string bounds = " + std::to_string(type_consistency.ignore_string_bounds) +
                    "\n    Prevent type widening = " + std::to_string(type_consistency.prevent_type_widening),
                Verbosity::DEBUG);
      }

      if (topic_name != NULL){
        logger.log_message("    Topic = " + std::string(topic_name),
                           Verbosity::DEBUG);
      }
      if (type_name != NULL){
        logger.log_message("    Type  = " + std::string(type_name),
                           Verbosity::DEBUG);
      }
      if (types_uri != NULL){
        logger.log_message("    Types URI = " + std::string(types_uri),
                           Verbosity::DEBUG);
      }
      if (xml_data_uri != NULL){
        logger.log_message("    XML Data URI = " + std::string(xml_data_uri),
                           Verbosity::DEBUG);
      }
      if (json_data_uri != NULL){
        logger.log_message("    JSON Data URI = " + std::string(json_data_uri),
                           Verbosity::DEBUG);
      }
      if (expected_echo_json_uri != NULL){
        logger.log_message("    Expected Echo JSON URI = "
                           + std::string(expected_echo_json_uri), Verbosity::DEBUG);
      }
      if (expected_echo_xml_uri != NULL){
        logger.log_message("    Expected Echo XML URI = "
                           + std::string(expected_echo_xml_uri), Verbosity::DEBUG);
      }
      if (partition != NULL && qos_library != NULL && qos_profile != NULL) {
        logger.log_message("    Partition = " + std::string(partition), Verbosity::DEBUG);
      }
    }
    return parse_ok;
  }
};

/*************************************************************/
class DPListener : public DomainParticipantListener
{
public:
  void on_inconsistent_topic         (Topic *topic,  const InconsistentTopicStatus &) {
    const char *topic_name = topic->get_name();
    const char *type_name  = topic->get_type_name();
    printf("%s() topic: '%s'  type: '%s'\n", __FUNCTION__, topic_name, type_name);
  }

  void on_offered_incompatible_qos(DataWriter *dw,  const OfferedIncompatibleQosStatus & status) {
    Topic      *topic       = dw->get_topic( );
    const char *topic_name  = topic->get_name( );
    const char *type_name   = topic->get_type_name( );
    const char *policy_name = NULL;
    policy_name = get_qos_policy_name(status.last_policy_id);
    printf("%s() topic: '%s'  type: '%s' : %d (%s)\n", __FUNCTION__,
           topic_name, type_name,
           status.last_policy_id,
           policy_name );
  }

  void on_publication_matched (DataWriter *dw, const PublicationMatchedStatus & status) {
    Topic      *topic      = dw->get_topic( );
    const char *topic_name = topic->get_name( );
    const char *type_name  = topic->get_type_name( );
    printf("%s() topic: '%s'  type: '%s' : matched readers %d (change = %d)\n", __FUNCTION__,
           topic_name, type_name, status.current_count, status.current_count_change);
  }

  void on_offered_deadline_missed (DataWriter *dw, const OfferedDeadlineMissedStatus & status) {
    Topic      *topic      = dw->get_topic( );
    const char *topic_name = topic->get_name( );
    const char *type_name  = topic->get_type_name( );
    printf("%s() topic: '%s'  type: '%s' : (total = %d, change = %d)\n", __FUNCTION__,
           topic_name, type_name, status.total_count, status.total_count_change);
  }

  void on_liveliness_lost (DataWriter *dw, const LivelinessLostStatus & status) {
    Topic      *topic      = dw->get_topic( );
    const char *topic_name = topic->get_name( );
    const char *type_name  = topic->get_type_name( );
    printf("%s() topic: '%s'  type: '%s' : (total = %d, change = %d)\n", __FUNCTION__,
           topic_name, type_name, status.total_count, status.total_count_change);
  }

  void on_requested_incompatible_qos (DataReader *dr, const RequestedIncompatibleQosStatus & status) {
    TopicDescription *td         = dr->get_topicdescription( );
    const char       *topic_name = td->get_name( );
    const char       *type_name  = td->get_type_name( );
    const char *policy_name = NULL;
    policy_name = get_qos_policy_name(status.last_policy_id);
    printf("%s() topic: '%s'  type: '%s' : %d (%s)\n", __FUNCTION__,
           topic_name, type_name, status.last_policy_id,
           policy_name);
  }

  void on_subscription_matched (DataReader *dr, const SubscriptionMatchedStatus & status) {
    TopicDescription *td         = dr->get_topicdescription( );
    const char       *topic_name = td->get_name( );
    const char       *type_name  = td->get_type_name( );
    printf("%s() topic: '%s'  type: '%s' : matched writers %d (change = %d)\n", __FUNCTION__,
           topic_name, type_name, status.current_count, status.current_count_change);
  }

  void on_requested_deadline_missed (DataReader *dr, const RequestedDeadlineMissedStatus & status) {
    TopicDescription *td         = dr->get_topicdescription( );
    const char       *topic_name = td->get_name( );
    const char       *type_name  = td->get_type_name( );
    printf("%s() topic: '%s'  type: '%s' : (total = %d, change = %d)\n", __FUNCTION__,
           topic_name, type_name, status.total_count, status.total_count_change);
  }

  void on_liveliness_changed (DataReader *dr, const LivelinessChangedStatus & status) {
    TopicDescription *td         = dr->get_topicdescription( );
    const char       *topic_name = td->get_name( );
    const char       *type_name  = td->get_type_name( );
    printf("%s() topic: '%s'  type: '%s' : (alive = %d, not_alive = %d)\n", __FUNCTION__,
           topic_name, type_name, status.alive_count, status.not_alive_count);
  }

  void on_sample_rejected (DataReader *, const SampleRejectedStatus &) {}
  void on_data_available (DataReader *) {}
  void on_sample_lost (DataReader *, const SampleLostStatus &) {}
  void on_data_on_readers (Subscriber *) {}
};


/*************************************************************/
class TestApplication {

private:
  DPListener               dp_listener;

  DomainParticipantFactory *dpf;
  DomainParticipant        *dp;
  Publisher                *pub;
  Subscriber               *sub;
  Topic                    *topic;
  Topic                    *topic_echo;
  DataReader               *dr;
  DataWriter               *dw;
  DynamicType              *dt;

public:
  //-------------------------------------------------------------
  TestApplication()
  {
    dpf = NULL;
    dp  = NULL;

    pub = NULL;
    sub = NULL;
  }

  //-------------------------------------------------------------
  ~TestApplication()
  {
    if (dt)  CLEANUP_TYPE( dp, dt );
    if (dp)  dp->delete_contained_entities( );
    if (dpf) dpf->delete_participant( dp );
  }

  //-------------------------------------------------------------
  bool initialize(TestOptions *options)
  {
#ifndef OBTAIN_DOMAIN_PARTICIPANT_FACTORY
#define OBTAIN_DOMAIN_PARTICIPANT_FACTORY DomainParticipantFactory::get_instance()
#endif
    dpf = OBTAIN_DOMAIN_PARTICIPANT_FACTORY;
    if (dpf == NULL) {
      logger.log_message("failed to create participant factory (missing license?).", Verbosity::ERROR);
      return false;
    }
    logger.log_message("Participant Factory created", Verbosity::DEBUG);

#ifdef CONFIGURE_PARTICIPANT_FACTORY
    CONFIGURE_PARTICIPANT_FACTORY
#endif

    if (options->qos_file != NULL) {
        if (!LOAD_QOS_FILE(dpf, options->qos_file)) {
            logger.log_message("failed to load QoS file: " + std::string(options->qos_file), Verbosity::ERROR);
            return false;
        }
        logger.log_message("QoS file loaded: " + std::string(options->qos_file), Verbosity::DEBUG);
    }

    DomainParticipantQos dp_qos;
    if (!GET_PARTICIPANT_QOS(dp_qos, dpf, options->qos_file, options->qos_library, options->qos_profile)) {
        logger.log_message("Error loading participant QoS", Verbosity::ERROR);
        return false;
    }

    if (options->disable_type_info) {
        disable_type_information(dp_qos);
    }

    set_type_object_version(dp_qos, options->type_object_version);

    dp = dpf->create_participant( options->domain_id, dp_qos, &dp_listener, LISTENER_STATUS_MASK_ALL );
    if (dp == NULL) {
      logger.log_message("failed to create participant (missing license?).", Verbosity::ERROR);
      return false;
    }
    logger.log_message("Participant created", Verbosity::DEBUG);

    dt = CREATE_TYPE( dp, options->types_uri, options->type_name );
    if (dt == NULL) {
        logger.log_message("failed to create type", Verbosity::ERROR);
        return false;
    }

    if (options->print_typeid) {
        std::cout << "Printing type id:" << std::endl;
        PRINT_TYPEID(dt, options->type_object_version, options->type_id_minimal);
    }

    if (REGISTER_TYPE(dp, dt, options->type_name) != DDS_RETCODE_OK) {
        logger.log_message("failed to register type", Verbosity::ERROR);
        return false;
    }

    printf("Create topic: %s\n", options->topic_name );
    topic = dp->create_topic( options->topic_name, options->type_name, TOPIC_QOS_DEFAULT, NULL, 0);
    if (topic == NULL) {
      logger.log_message("failed to create topic", Verbosity::ERROR);
      return false;
    }

    std::string echo_topic_name = std::string(options->topic_name) + "_echo";
    topic_echo = dp->create_topic( echo_topic_name.c_str(), options->type_name, TOPIC_QOS_DEFAULT, NULL, 0);
    if (topic_echo == NULL) {
      logger.log_message("failed to create topic", Verbosity::ERROR);
      return false;
    }

    if ( options->publish ) {
        bool init_ok = init_publisher(options);
        init_ok = init_ok && init_subscriber(options, true);
        return init_ok;
    } else {
        bool init_ok = init_subscriber(options);
        init_ok = init_ok && init_publisher(options, true);
        return init_ok;
    }
  }

  //-------------------------------------------------------------
  bool run(TestOptions *options)
  {
    if ( options->publish ) {
      return run_publisher(options);
    } else if ( options->subscribe ) {
      return run_subscriber(options);
    }
    CLEANUP_TYPE( dp, dt );
    return false;
  }

  //-------------------------------------------------------------
  bool init_publisher(TestOptions *options, bool echo = false)
  {
    logger.log_message("Initializing Publisher", Verbosity::DEBUG);
    PublisherQos  pub_qos;
    DataWriterQos dw_qos;

    if (!GET_PUBLISHER_QOS(pub_qos, dpf, dp, options->qos_file, options->qos_library, options->qos_profile)) {
        logger.log_message("Error loading publisher QoS", Verbosity::ERROR);
        return false;
    }

    // only if qos profile not provided
    if (options->qos_profile == NULL) {
        if ( options->partition != NULL ) {
        StringSeq_push(pub_qos.partition.name, options->partition);
        }
    }

    pub = dp->create_publisher(pub_qos, NULL, 0);
    if (pub == NULL) {
      logger.log_message("failed to create publisher", Verbosity::ERROR);
      return false;
    }
    logger.log_message("Publisher created", Verbosity::DEBUG);
    logger.log_message("Data Writer QoS:", Verbosity::DEBUG);

    if (!GET_DATAWRITER_QOS(dw_qos, dpf, pub, options->qos_file, options->qos_library, options->qos_profile)) {
        logger.log_message("Error loading data writer QoS", Verbosity::ERROR);
        return false;
    }

    // only modify the qos if the profile is not set, except for the DataRepresentation
#if   defined(RTI_CONNEXT_DDS)
    DataRepresentationIdSeq data_representation_seq;
    data_representation_seq.ensure_length(1,1);
    data_representation_seq[0] = options->data_representation;
    dw_qos.representation.value = data_representation_seq;

#elif defined(TWINOAKS_COREDX) || defined(OPENDDS)
    dw_qos.representation.value.length(1);
    dw_qos.representation.value[0] = options->data_representation;
#endif

    logger.log_message("    Data_Representation = " + QosUtils::to_string(dw_qos.representation.value[0]), Verbosity::DEBUG);
    if ( options->ownership_strength != -1 ) {
      dw_qos.ownership.kind = EXCLUSIVE_OWNERSHIP_QOS;
      dw_qos.ownership_strength.value = options->ownership_strength;
    }

    if (options->qos_profile == NULL) {
        dw_qos.reliability.kind = options->reliability_kind;
        logger.log_message("    Reliability = " + QosUtils::to_string(dw_qos.reliability.kind), Verbosity::DEBUG);
        dw_qos.durability.kind  = options->durability_kind;
        logger.log_message("    Durability = " + QosUtils::to_string(dw_qos.durability.kind), Verbosity::DEBUG);

        if ( options->ownership_strength == -1 ) {
            dw_qos.ownership.kind = SHARED_OWNERSHIP_QOS;
        }
        logger.log_message("    Ownership = " + QosUtils::to_string(dw_qos.ownership.kind), Verbosity::DEBUG);
        if (dw_qos.ownership.kind == EXCLUSIVE_OWNERSHIP_QOS){
            logger.log_message("    OwnershipStrength = " + std::to_string(dw_qos.ownership_strength.value), Verbosity::DEBUG);
        }

        if ( options->deadline_interval > 0 ) {
            dw_qos.deadline.period.sec      = options->deadline_interval;
            dw_qos.deadline.period.nanosec  = 0;
        }
        logger.log_message("    DeadlinePeriod = " + std::to_string(dw_qos.deadline.period.sec), Verbosity::DEBUG);

        // options->history_depth < 0 means leave default value
        if ( options->history_depth > 0 )  {
            dw_qos.history.kind  = KEEP_LAST_HISTORY_QOS;
            dw_qos.history.depth = options->history_depth;
        }
        else if ( options->history_depth == 0 ) {
            dw_qos.history.kind  = KEEP_ALL_HISTORY_QOS;
        }
        logger.log_message("    History = " + QosUtils::to_string(dw_qos.history.kind), Verbosity::DEBUG);
        if (dw_qos.history.kind == KEEP_LAST_HISTORY_QOS){
            logger.log_message("    HistoryDepth = " + std::to_string(dw_qos.history.depth), Verbosity::DEBUG);
        }

    }

    if (echo) {
        dw = pub->create_datawriter( topic_echo, dw_qos, NULL, 0);
        printf("Create writer for topic: %s type: %s\n", topic_echo->get_name(), options->type_name );
    } else {
        dw = pub->create_datawriter( topic, dw_qos, NULL, 0);
        printf("Create writer for topic: %s type: %s\n", topic->get_name(), options->type_name );
    }

    if (dw == NULL) {
      logger.log_message("failed to create datawriter", Verbosity::ERROR);
      return false;
    }

    logger.log_message("Data Writer created", Verbosity::DEBUG);

    return true;
  }

  //-------------------------------------------------------------
  bool init_subscriber(TestOptions *options, bool echo = false)
  {
    SubscriberQos sub_qos;
    DataReaderQos dr_qos;

    if (!GET_SUBSCRIBER_QOS(sub_qos, dpf, dp, options->qos_file, options->qos_library, options->qos_profile)) {
        logger.log_message("Error loading subscriber QoS", Verbosity::ERROR);
        return false;
    }

    if (options->qos_profile == NULL) {
        if ( options->partition != NULL ) {
            StringSeq_push(sub_qos.partition.name, options->partition);
        }
    }

    sub = dp->create_subscriber( sub_qos, NULL, 0 );
    if (sub == NULL) {
      logger.log_message("failed to create subscriber", Verbosity::ERROR);
      return false;
    }
    logger.log_message("Subscriber created", Verbosity::DEBUG);
    logger.log_message("Data Reader QoS:", Verbosity::DEBUG);

    if (!GET_DATAREADER_QOS(dr_qos, dpf, sub, options->qos_file, options->qos_library, options->qos_profile)) {
        logger.log_message("Error loading data reader QoS", Verbosity::ERROR);
        return false;
    }

    // only modify the qos if the profile is not set, except for the DataRepresentation

#if   defined(RTI_CONNEXT_DDS)
    DataRepresentationIdSeq data_representation_seq;
    data_representation_seq.ensure_length(1,1);
    data_representation_seq[0] = options->data_representation;
    dr_qos.representation.value = data_representation_seq;
#elif defined(TWINOAKS_COREDX) || defined(OPENDDS)
    dr_qos.representation.value.length(1);
    dr_qos.representation.value[0] = options->data_representation;
#endif
    logger.log_message("    DataRepresentation = " + QosUtils::to_string(dr_qos.representation.value[0]), Verbosity::DEBUG);
    if ( options->ownership_strength != -1 ) {
      dr_qos.ownership.kind = EXCLUSIVE_OWNERSHIP_QOS;
    }

    if (options->qos_profile == NULL) {
        dr_qos.reliability.kind = options->reliability_kind;
        logger.log_message("    Reliability = " + QosUtils::to_string(dr_qos.reliability.kind), Verbosity::DEBUG);
        dr_qos.durability.kind  = options->durability_kind;
        logger.log_message("    Durability = " + QosUtils::to_string(dr_qos.durability.kind), Verbosity::DEBUG);

        logger.log_message("    Ownership = " + QosUtils::to_string(dr_qos.ownership.kind), Verbosity::DEBUG);
        if ( options->timebasedfilter_interval > 0) {
            dr_qos.time_based_filter.minimum_separation.sec      = options->timebasedfilter_interval;
            dr_qos.time_based_filter.minimum_separation.nanosec  = 0;
        }
        logger.log_message("    TimeBasedFilter = " + std::to_string(dr_qos.time_based_filter.minimum_separation.sec), Verbosity::DEBUG);

        if ( options->deadline_interval > 0 ) {
            dr_qos.deadline.period.sec      = options->deadline_interval;
            dr_qos.deadline.period.nanosec  = 0;
        }
        logger.log_message("    DeadlinePeriod = " + std::to_string(dr_qos.deadline.period.sec), Verbosity::DEBUG);

        // options->history_depth < 0 means leave default value
        if ( options->history_depth > 0 )  {
            dr_qos.history.kind  = KEEP_LAST_HISTORY_QOS;
            dr_qos.history.depth = options->history_depth;
        }
        else if ( options->history_depth == 0 ) {
            dr_qos.history.kind  = KEEP_ALL_HISTORY_QOS;
        }
        logger.log_message("    History = " + QosUtils::to_string(dr_qos.history.kind), Verbosity::DEBUG);
        if (dr_qos.history.kind == KEEP_LAST_HISTORY_QOS){
            logger.log_message("    HistoryDepth = " + std::to_string(dr_qos.history.depth), Verbosity::DEBUG);
        }
    }

    dr_qos.type_consistency = options->type_consistency;
    logger.log_message("    TypeConsistency * kind = "  + QosUtils::to_string(dr_qos.type_consistency.kind), Verbosity::DEBUG );
    logger.log_message("                    * ignore_sequence_bounds = "  + std::to_string(dr_qos.type_consistency.ignore_sequence_bounds ), Verbosity::DEBUG );
    logger.log_message("                    * ignore_string_bounds   = "  + std::to_string(dr_qos.type_consistency.ignore_string_bounds), Verbosity::DEBUG );
    logger.log_message("                    * ignore_member_names    = "  + std::to_string(dr_qos.type_consistency.ignore_member_names), Verbosity::DEBUG );
    logger.log_message("                    * prevent_type_widening  = "  + std::to_string(dr_qos.type_consistency.prevent_type_widening), Verbosity::DEBUG );
    logger.log_message("                    * force_type_validation  = "  + std::to_string(dr_qos.type_consistency.force_type_validation), Verbosity::DEBUG );

    if (echo) {
        dr = sub->create_datareader(topic_echo, dr_qos, NULL, LISTENER_STATUS_MASK_NONE);
        printf("Create reader for topic: %s\n", topic_echo->get_name() );
    } else {
        dr = sub->create_datareader(topic, dr_qos, NULL, LISTENER_STATUS_MASK_NONE);
        printf("Create reader for topic: %s\n", topic->get_name() );
    }

    if (dr == NULL) {
      logger.log_message("failed to create datareader", Verbosity::ERROR);
      return false;
    }
    logger.log_message("Data Reader created", Verbosity::DEBUG);
    return true;
  }

  bool run_subscriber_echo(DDS::DynamicData *published_sample)
  {

    ReturnCode_t     retval;
    DynamicDataSeq   samples;
    SampleInfoSeq    sample_infos;
    bool data_read = false;
    struct DDS_Duration_t wait_timeout = { 1, 0 };
    printf("Waiting for echoed sample...\n");

    do {
        DynamicDataReader * ddr = dynamic_cast<DDS::DynamicDataReader*>(dr);
        StatusCondition *status_condition = ddr->get_statuscondition();
        if (status_condition == NULL) {
            logger.log_message("failed to get statuscondition", Verbosity::ERROR);
            return false;
        }
        retval = status_condition->set_enabled_statuses(DDS_DATA_AVAILABLE_STATUS);
        if (retval != DDS_RETCODE_OK) {
            logger.log_message("failed to set enabled statuses", Verbosity::ERROR);
            return false;
        }
        WaitSet *waitset = new WaitSet();
        if (waitset == NULL) {
            logger.log_message("failed to create waitset", Verbosity::ERROR);
            return false;
        }
        retval = waitset->attach_condition(status_condition);
        if (retval != DDS_RETCODE_OK) {
            logger.log_message("failed to attach condition to waitset", Verbosity::ERROR);
            return false;
        }

        ConditionSeq active_conditions_seq;
        retval = waitset->wait(active_conditions_seq, wait_timeout);
        // We get to timeout if no conditions were triggered
        if (retval == DDS_RETCODE_TIMEOUT) {
            return data_read;
        } else if (retval != DDS_RETCODE_OK) {
            std::cerr << "wait returned error: " << retval << std::endl;
            return false;
        }
        // DATA_AVAILABLE_STATUS is triggered, we can take the data
        retval = ddr->take ( samples,
                             sample_infos,
                             LENGTH_UNLIMITED,
                             ANY_SAMPLE_STATE,
                             ANY_VIEW_STATE,
                             ANY_INSTANCE_STATE );
        if (retval == RETCODE_OK) {
          unsigned int i;
          for (i = 0; i < (unsigned int) samples.length(); i++)  {
#if   defined(RTI_CONNEXT_DDS)
            DynamicData        *sample      = &samples[i];
            SampleInfo         *sample_info = &sample_infos[i];
#elif defined(TWINOAKS_COREDX)
            DynamicData        *sample      = samples[i];
            SampleInfo         *sample_info = sample_infos[i];
#endif

            if (sample_info->valid_data)  {
              printf( "echo sample_received()\n" );
              PRINT_DATA(sample);
              data_read = true;
              // to avoid extra copies, we compare the samples here instead of
              // returning the sample and comparing in the caller
              if (*sample == *published_sample) {
                printf("Echoed sample is the same as published\n");
              } else {
                printf("Echoed sample is not the same as published\n");
              }
            }
          }

          ddr->return_loan(samples, sample_infos);
        }
    } while (retval == RETCODE_OK);

    return true;
  }

  bool run_publisher_echo(DDS::DynamicData *sample, unsigned int num_samples)
  {
    printf("Echoing sample...\n\n");
    unsigned int samples_written = 0;

    if (num_samples == 0) {
      return true;
    }

    while (samples_written < num_samples) {
      DynamicDataWriter *ddw = dynamic_cast<DynamicDataWriter *>(dw);
      ddw->write(*sample, HANDLE_NIL);
      samples_written++;
      if (samples_written < num_samples) {
        usleep(1000000);
      }
    }
    return true;
  }

  //-------------------------------------------------------------
  bool run_subscriber(TestOptions *options)
  {
    while ( ! all_done )  {
      ReturnCode_t     retval;
      DynamicDataSeq   samples;
      SampleInfoSeq    sample_infos;

      do {
        DynamicDataReader * ddr = dynamic_cast<DDS::DynamicDataReader*>(dr);
        retval = ddr->take ( samples,
                             sample_infos,
                             LENGTH_UNLIMITED,
                             ANY_SAMPLE_STATE,
                             ANY_VIEW_STATE,
                             ANY_INSTANCE_STATE );
        if (retval == RETCODE_OK) {
          unsigned int i;
          for (i = 0; i < (unsigned int) samples.length(); i++)  {
#if   defined(RTI_CONNEXT_DDS)
            DynamicData        *sample      = &samples[i];
            SampleInfo         *sample_info = &sample_infos[i];
#elif defined(TWINOAKS_COREDX)
            DynamicData        *sample      = samples[i];
            SampleInfo         *sample_info = sample_infos[i];
#endif

            if (sample_info->valid_data)  {
              printf( "sample_received:\n" );
              PRINT_DATA(sample);

              if (CHECK_DATA(sample, options->xml_data_uri, options->json_data_uri)) {
                printf("Received sample is the same as loaded\n");
              } else {
                printf("Received sample is not the same as loaded\n");
              }
              run_publisher_echo(sample, 1);
            }
          }

        }

        ddr->return_loan(samples, sample_infos);

      } while (retval == RETCODE_OK);

      usleep(100000);
    }

    return true;
  }

  //-------------------------------------------------------------
  bool run_publisher(TestOptions *options)
  {
    DDS::DynamicData * dd = CREATE_DATA(dt);
    if (dd == NULL) {
        logger.log_message("Error creating DynamicData", Verbosity::ERROR);
        return false;
    }
    if (INIT_DATA(dd, options->xml_data_uri, options->json_data_uri)
            != DDS_RETCODE_OK) {
        logger.log_message("Error initializing data", Verbosity::ERROR);
        return false;
    }

    // Normally the echoed data must equal the published sample. Appendable
    // tests replace this alias with data whose appended members default to 0.
    DDS::DynamicData *expected_echo = dd;
    if (options->expected_echo_xml_uri != NULL
            || options->expected_echo_json_uri != NULL) {
      expected_echo = CREATE_DATA(dt);
      if (expected_echo == NULL
              || INIT_DATA(expected_echo, options->expected_echo_xml_uri,
                    options->expected_echo_json_uri) != DDS_RETCODE_OK) {
        logger.log_message("Error initializing expected echo data", Verbosity::ERROR);
        if (expected_echo != NULL) {
          CLEANUP_DATA(expected_echo);
        }
        CLEANUP_DATA(dd);
        return false;
      }
    }

    while (!all_done) {
      DynamicDataWriter *ddw = dynamic_cast<DynamicDataWriter *>(dw);
      std::cout << std::endl << "Publishing sample..." << std::endl;
      ddw->write(*dd, HANDLE_NIL);
      if (options->print_samples) {
          printf(" Wrote:\n" );
          PRINT_DATA( dd );
      }
      run_subscriber_echo(expected_echo);
    }
    if (expected_echo != dd) {
      CLEANUP_DATA(expected_echo);
    }
    CLEANUP_DATA( dd );
    return true;
  }
};

/*************************************************************/
int main( int argc, char * argv[] )
{
  install_sig_handlers();

  TestOptions options;
  bool parseResult = options.parse(argc, argv);
  if ( !parseResult  ) {
    exit(ERROR_PARSING_ARGUMENTS);
  }
  TestApplication testApp;
  if ( !testApp.initialize(&options) ) {
    exit(ERROR_INITIALIZING);
  }
  if ( !testApp.run(&options) ) {
    exit(ERROR_RUNNING);
  }

  printf("Done.\n");

  return 0;
}
