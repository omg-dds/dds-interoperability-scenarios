
#include <dds/dds.hh>
#include <dds/dds_typesupport.hh>
#include <dds/qos_provider.hh>
#include <dds/xtypes.hh>
#include <dds/xtypes_dtype.h>

#define DDS_BOOLEAN_TRUE         (1)
#define DDS_BOOLEAN_FALSE        (0)
#define LISTENER_STATUS_MASK_ALL (ALL_STATUS)

#if (COREDX_DDS_VERSION_MAJOR < 6)
static bool send_type_info = true;
#endif

void StringSeq_push(DDS::StringSeq  &string_seq, const char *elem)
{
  char * e = NULL;
  if ( elem )
    {
      e = new char[strlen(elem)+1];
      if ( e )
        {
          strcpy( e, elem );
          string_seq.push_back(e);
        }
    }
}

const char *get_qos_policy_name(DDS_QosPolicyId_t policy_id)
{
  return DDS_qos_policy_str(policy_id);
}

bool LOAD_QOS_FILE(DDS::DomainParticipantFactory *dpf,
                   const char *qos_file )
{
  // noop, we'll do it each time
  return true;
}

bool GET_PARTICIPANT_QOS(DDS::DomainParticipantQos & qos, DDS::DomainParticipantFactory * dpf,
                         const char * qos_file, const char * qos_library, const char * qos_profile)
{
  bool rval = false;

  if ( qos_file )
    {
      DDS::QosProvider * qos_provider = new DDS::QosProvider( qos_file, qos_profile );
      if ( qos_provider )
        {
          DDS::DomainParticipantQos        * p_qos = qos_provider->get_participant_qos( NULL );
          if ( p_qos )
            {
              qos = * p_qos;
              qos_provider->return_participant_qos( p_qos );
              rval = true;
            }
          delete qos_provider;
        }
    }
  if ( !rval )
    {
      dpf->get_default_participant_qos( qos );
      rval = true;
    }

  return rval;
}

bool GET_PUBLISHER_QOS(DDS::PublisherQos & qos,
                       DDS::DomainParticipantFactory * dpf,
                       DDS::DomainParticipant * dp,
                       const char * qos_file, const char * qos_library, const char * qos_profile)
{
  bool rval = false;
  if ( qos_file )
    {
      DDS::QosProvider  * qos_provider = new DDS::QosProvider( qos_file, qos_profile );
      if ( qos_provider )
        {
          DDS::PublisherQos * p_qos = qos_provider->get_publisher_qos( NULL );
          if ( p_qos )
            {
              qos = * p_qos;
              qos_provider->return_publisher_qos( p_qos );
              rval = true;
            }
          delete qos_provider;
        }
    }
  if ( !rval )
    {
      dp->get_default_publisher_qos( qos );
      rval = true;
    }
  return rval;
}

bool GET_SUBSCRIBER_QOS(DDS::SubscriberQos & qos,
                        DDS::DomainParticipantFactory * dpf,
                        DDS::DomainParticipant * dp,
                        const char * qos_file, const char * qos_library, const char * qos_profile)
{
  bool rval = false;
  if ( qos_file )
    {
      DDS::QosProvider  * qos_provider = new DDS::QosProvider( qos_file, qos_profile );
      if ( qos_provider )
        {
          DDS::SubscriberQos * p_qos = qos_provider->get_subscriber_qos( NULL );
          if ( p_qos )
            {
              qos = * p_qos;
              qos_provider->return_subscriber_qos( p_qos );
              rval = true;
            }
          delete qos_provider;
        }
    }
  if ( !rval )
    {
      dp->get_default_subscriber_qos( qos );
      rval = true;
    }
  return rval;
}

bool GET_DATAWRITER_QOS(DDS::DataWriterQos & qos,
                        DDS::DomainParticipantFactory * dpf,
                        DDS::Publisher * pub,
                        const char * qos_file, const char * qos_library, const char * qos_profile)
{
  bool rval = false;
  if ( qos_file )
    {
      DDS::QosProvider  * qos_provider = new DDS::QosProvider( qos_file, qos_profile );
      if ( qos_provider )
        {
          DDS::DataWriterQos * p_qos = qos_provider->get_datawriter_qos( NULL );
          if ( p_qos )
            {
              qos = * p_qos;
              qos_provider->return_datawriter_qos( p_qos );
              rval = true;
            }
          delete qos_provider;
        }
    }
  if ( !rval )
    {
      pub->get_default_datawriter_qos( qos );
      rval = true;
    }
#if (COREDX_DDS_VERSION_MAJOR < 6)
  if ( !send_type_info )
    qos.rtps_writer.send_typecode = 0;
#endif  
  return rval;
}

bool GET_DATAREADER_QOS(DDS::DataReaderQos & qos,
                        DDS::DomainParticipantFactory * dpf,
                        DDS::Subscriber * sub,
                        const char * qos_file, const char * qos_library, const char * qos_profile)
{
  bool rval = false;
  if ( qos_file )
    {
      DDS::QosProvider  * qos_provider = new DDS::QosProvider( qos_file, qos_profile );
      if ( qos_provider )
        {
          DDS::DataReaderQos * p_qos = qos_provider->get_datareader_qos( NULL );
          if ( p_qos )
            {
              qos = * p_qos;
              qos_provider->return_datareader_qos( p_qos );
              rval = true;
            }
          delete qos_provider;
        }
    }
  if ( !rval )
    {
      sub->get_default_datareader_qos( qos );
      rval = true;
    }
#if (COREDX_DDS_VERSION_MAJOR < 6)
  if ( !send_type_info )
    qos.rtps_reader.send_typecode = 0;
#endif  
  return rval;
}

DDS::TypeConsistencyEnforcementQosPolicy
TypeConsistency_get_default(void) {
  DDS::TypeConsistencyEnforcementQosPolicy rval;
  DDS::DomainParticipantFactory *dpf =  DDS::DomainParticipantFactory::get_instance();
  if ( dpf )
    {
      DDS::DomainParticipantFactoryQos dpf_qos;
      dpf->get_qos( dpf_qos );
      dpf_qos.entity_factory.autoenable_created_entities = 0;
      dpf->set_qos( dpf_qos );
  
      DDS::DomainParticipant * dp = dpf->create_participant( 0, DDS::PARTICIPANT_QOS_DEFAULT, NULL, 0 );
      if ( dp )
        {
          DDS::Subscriber * sub = dp->create_subscriber( DDS::SUBSCRIBER_QOS_DEFAULT, NULL, 0 );
          DDS::DataReaderQos dr_qos;
          sub->get_default_datareader_qos( dr_qos );
          rval = dr_qos.type_consistency;  
          dp->delete_contained_entities( );
          dpf->delete_participant( dp );
        }
      dpf->get_qos( dpf_qos );
      dpf_qos.entity_factory.autoenable_created_entities = 1;
      dpf->set_qos( dpf_qos );
    }
  return rval;
}

void disable_type_information(DDS::DomainParticipantQos &dp_qos) {
#if (COREDX_DDS_VERSION_MAJOR >= 6)
  dp_qos.discovery.send_typeobj_v1 = 1;
  dp_qos.discovery.send_typeobj_v2 = 0;
#else
  send_type_info = false;
#endif
}

void set_type_object_version(DDS::DomainParticipantQos &dp_qos, int version)
{
#if (COREDX_DDS_VERSION_MAJOR >= 6)
  if (version == 1) {
    dp_qos.discovery.send_typeobj_v1 = 1;
    dp_qos.discovery.send_typeobj_v2 = 0;
  } else if (version == 2) {
    dp_qos.discovery.send_typeobj_v1 = 0;
    dp_qos.discovery.send_typeobj_v2 = 1;
  } else {
    std::cerr << "Unsupported Type Object version: " << version
              << ". Using default." << std::endl;
  }
#else
  /* v5 supports only TypeObj_v1... */
  if ( version != 1 )
    fprintf( stderr, "CoreDX DDS prior to v6 supports only TypeObject_v1.\n" );
#endif
}

void
print_typeid_v1(DDS::DynamicType *dt) {
  // TODO...
  //   type_id = type_object->the_type._u.constructed_type_id;
  // std::cout << "Type Object V1 - Type ID: " << type_id << std::endl;
}

void
print_typeid_v2(DDS::DynamicType *dt, bool minimal_type_id) {
  DDS_XTypes_TypeIdentifier tid;
  DDS_XTypes_TypeIdentifier_init( &tid );
  char buf[128];

  if (minimal_type_id) {
    CDX::DynamicTypeHelper::DynamicType_to_TypeIdentifier( dt, &tid, DDS_XTypes_EK_MINIMAL );
    DDS_XTypes_TypeIdentifier_to_str( &tid, buf, 128 );
    std::cout << "Type Object V2 - Minimal Equivalence Hash: " << buf << std::endl;
  } else {
    CDX::DynamicTypeHelper::DynamicType_to_TypeIdentifier( dt, &tid, DDS_XTypes_EK_COMPLETE );
    DDS_XTypes_TypeIdentifier_to_str( &tid, buf, 128 );
    std::cout << "Type Object V2 - Complete Equivalence Hash: " << buf << std::endl;
  }

  DDS_XTypes_TypeIdentifier_clear( &tid );
}

void
PRINT_TYPEID(DDS::DynamicType *dt, int version, bool minimal_type_id)
{
    if (version == 1) {
        print_typeid_v1(dt);
    } else if (version == 2) {
      print_typeid_v2(dt, minimal_type_id );
    } else {
        std::cerr << "Unsupported Type Object version: " << version
                << ". Cannot print type information." << std::endl;
    }
}


DDS::DynamicType  *
CREATE_TYPE( DDS::DomainParticipant * dp,
             const char * types_uri,
             const char * type_name )
{
  DDS::DynamicType               * dt     = NULL;
  if ( dp && types_uri && type_name )
    {
      DDS::DynamicTypeBuilderFactory * dtbf   =
        DDS::DynamicTypeBuilderFactoryXml::get_instance( );
      if ( dtbf )
        {
          DDS::DynamicTypeBuilder        * dtb  =
            dtbf->create_type_w_uri ( types_uri,
                                      type_name,
                                      NULL );
          if ( dtb )
            {
              dt = dtb->build( );
              dtbf->delete_type_builder( dtb );
            }
        }
    }
  return dt;
}

DDS::ReturnCode_t
REGISTER_TYPE( DDS::DomainParticipant * dp,
               DDS::DynamicType       * dt,
               const char             * type_name )
{
  DDS::ReturnCode_t              retval = DDS::RETCODE_ERROR;
  if ( dp && dt && type_name )
    {
      DDS::DynamicTypeSupport * dts =
        DDS::DynamicTypeSupport::create_type_support ( dt );
      if ( dts )
        {
          retval = dts->register_type( dp, type_name );
        }
    }
  return retval;
}

void
CLEANUP_TYPE( DDS::DomainParticipant * dp,
              DDS::DynamicType       * dt )
{
  if ( dp && dt )
    {
      DDS::DynamicTypeBuilderFactory * dtbf   =
        DDS::DynamicTypeBuilderFactoryXml::get_instance( );
      dtbf->delete_type( dt );
    }
}

DDS::DynamicData *
CREATE_DATA( DDS::DynamicType       * dt )
{
  DDS::DynamicData * retval = NULL;
  DDS::DynamicDataFactory * ddf = DDS::DynamicDataFactory::get_instance();
  if ( ddf )
    {
      retval = ddf->create_data( dt );
    }
  return retval;
}

DDS::ReturnCode_t
INIT_DATA( DDS::DynamicData    * dd,
           const char          * xml_data_uri,
           const char          * json_data_uri )
{
  DDS::ReturnCode_t              retval = DDS::RETCODE_ERROR;
  if ( dd )
    {
      fflush( stderr );
      if ( xml_data_uri )
        {
          printf("Loading data from xml: %s\n", xml_data_uri );
          retval = coredx::DynamicData_init_from_xmluri( dd, xml_data_uri );
        }
      else
        {
          /* no specific data, just init to 'defaults' */
          fprintf( stderr, "[ No data to load. Using empty sample... ]\n" );
          fflush( stderr );
          retval = DDS::RETCODE_OK;
        }
    }
  return retval;
}
   
void
PRINT_DATA( DDS::DynamicData  * dd )
{
  // coredx::DynamicData_print( stderr, dd, 0 );
  coredx::DynamicData_print_xml( stdout, dd, 0 );
}

void CLEANUP_DATA(DDS::DynamicData *dd)
{
  DDS::DynamicDataFactory * ddf = DDS::DynamicDataFactory::get_instance();
  ddf->delete_data( dd );
}


bool
CHECK_DATA(DDS::DynamicData *dd,
           const char *xml_data_uri,
           const char *json_data_uri)
{
  bool retval = false;

  if (dd == NULL && json_data_uri == NULL) {
    return retval;
  }

  DDS::DynamicData *data_check =
    CREATE_DATA( (DDS::DynamicType *) dd->get_type() );
  
  if (data_check == NULL) {
    retval = false;
    goto done;
  }
  if (INIT_DATA(data_check, xml_data_uri, json_data_uri) != DDS_RETCODE_OK) {
    retval = false;
    goto done;
  }

  retval = dd->equals(data_check);
  if ( !retval )
    {
      printf("Expected:\n");
      PRINT_DATA( data_check );
    }
  
 done:
  if (data_check != NULL) {
    CLEANUP_DATA(data_check);
  }
  return retval;
}
