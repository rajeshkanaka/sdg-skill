# yaml-language-server: $schema=https://sdg-skill.io/schema/contract-v1.schema.json
apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: my-dataset-911
  description: Synthetic dataset contract authored by sdg-skill from ./schema.sql.
  owner: rajesh.pandhare@kanakasoftware.com
  labels:
    compliance: none
    generated_at: '2026-05-09T12:46:04Z'
    generator: sdg-skill-authoring/0.1.0
requires:
  india: ^1.0.0
spec:
  schema_reference:
    path: ./schema.sql
    sha256: d77a8b52b190048bc655db1d2f5ea0f0807cc7435f87263a5ed3d27981c72864
    ddl_flavor: postgresql
  defaults:
    locale: en-IN
  llm:
    do_not_invent:
      - tblAnnotations.iCreatedBy
      - tblAnnotations.iFKOrthomosaicImageId
      - tblAnnotations.iFKThreeDModelId
      - tblAnnotations.iModifiedBy
      - tblComments.iCreatedBy
      - tblComments.iFKAnnotationId
      - tblComments.iModifiedBy
      - tblCustOrganizations.iCreatedBy
      - tblCustOrganizations.iModifiedBy
      - tblDroneFlightRequests.iCreatedBy
      - tblDroneFlightRequests.iFKCancelledByUserMasterId
      - tblDroneFlightRequests.iFKProjectId
      - tblDroneFlightRequests.iModifiedBy
      - tblDroneFlights.iCreatedBy
      - tblDroneFlights.iFKDroneFlightRequestId
      - tblDroneFlights.iFKProjectId
      - tblDroneFlights.iModifiedBy
      - tblFileFormatMaster.iCreatedBy
      - tblFileFormatMaster.iModifiedBy
      - tblFileMetadata.iCreatedBy
      - tblFileMetadata.iFKUploadedBy
      - tblFileMetadata.iModifiedBy
      - tblInvitationTokens.iCreatedBy
      - tblInvitationTokens.iFKUserMasterId
      - tblInvitationTokens.iModifiedBy
      - tblMeasurements.iCreatedBy
      - tblMeasurements.iFKOrthomosaicImageId
      - tblMeasurements.iFKThreeDModelId
      - tblMeasurements.iModifiedBy
      - tblOrthomosaicImages.iCreatedBy
      - tblOrthomosaicImages.iFKDroneFlightId
      - tblOrthomosaicImages.iFKFileFormatMasterId
      - tblOrthomosaicImages.iModifiedBy
      - tblProjects.iCreatedBy
      - tblProjects.iFKCustOrganizationId
      - tblProjects.iModifiedBy
      - tblReports.iCreatedBy
      - tblReports.iFKProjectId
      - tblReports.iModifiedBy
      - tblRoleMaster.iCreatedBy
      - tblRoleMaster.iModifiedBy
      - tblThreeDModels.iCreatedBy
      - tblThreeDModels.iFKDroneFlightId
      - tblThreeDModels.iFKFileFormatMasterId
      - tblThreeDModels.iModifiedBy
      - tblUserMaster.iCreatedBy
      - tblUserMaster.iFKCustOrganizationId
      - tblUserMaster.iModifiedBy
      - tblUserRoles.iCreatedBy
      - tblUserRoles.iFKRoleMasterId
      - tblUserRoles.iFKUserMasterId
      - tblUserRoles.iModifiedBy
  tables:
    tblCustOrganizations:
      rows: 100
      columns:
        iPKCustOrganizationId:
          generator: core.uuid_v4
        strCustName:
          generator: core.full_name
        strImageUrl:
          generator: core.url_image
        strDescription:
          generator: core.lorem_short
        strAddressLine1:
          generator: core.address_line
          pii:
            is_pii: true
            policy: synthetic
        strAddressLine2:
          generator: core.address_line
          pii:
            is_pii: true
            policy: synthetic
        strCity:
          generator: india.city
        strCountry:
          generator: core.country
        strPinCode:
          generator: india.pin_code
        strCustStatus:
          generator: core.enum_from_check
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblUserMaster:
      rows: 10
      columns:
        iPKUserMasterId:
          generator: core.uuid_v4
        iFKCustOrganizationId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblCustOrganizations.iPKCustOrganizationId
        strFirebaseUid:
          generator: core.firebase_uid
        strFirstName:
          generator: core.first_name
          pii:
            is_pii: true
            policy: synthetic
        strLastName:
          generator: core.last_name
          pii:
            is_pii: true
            policy: synthetic
        strEmail:
          generator: core.pii_email
          pii:
            is_pii: true
            policy: synthetic
        strPhone:
          generator: india.phone
          pii:
            is_pii: true
            policy: synthetic
        strPasswordHash:
          generator: core.lorem_short
        strUserStatus:
          generator: core.enum_from_check
        bIsRegistered:
          generator: core.boolean
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblFileFormatMaster:
      rows: 10
      columns:
        iPKFileFormatMasterId:
          generator: core.uuid_v4
        strFormatName:
          generator: core.full_name
        strFormatDescription:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblFileMetadata:
      rows: 100
      columns:
        iPKFileMetadataId:
          generator: core.uuid_v4
        strFileName:
          generator: core.file_path
        strFileUrl:
          generator: core.lorem_short
        strFileType:
          generator: core.lorem_short
        iFileSizeBytes:
          generator: core.lorem_short
        strModule:
          generator: core.lorem_short
        strReferenceId:
          generator: core.lorem_short
        iFKUploadedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblInvitationTokens:
      rows: 100
      columns:
        iPKInvitationTokenId:
          generator: core.uuid_v4
        iFKUserMasterId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        strToken:
          generator: core.lorem_short
        dtExpiresAt:
          generator: core.timestamp_recent
        bIsUsed:
          generator: core.boolean
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblProjects:
      rows: 100
      columns:
        iPKProjectId:
          generator: core.uuid_v4
        iFKCustOrganizationId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblCustOrganizations.iPKCustOrganizationId
        strName:
          generator: core.full_name
        strDescription:
          generator: core.lorem_short
        strSiteAddressLine1:
          generator: core.lorem_short
        strSiteAddressLine2:
          generator: core.lorem_short
        strCity:
          generator: india.city
        strCountry:
          generator: core.country
        strPinCode:
          generator: india.pin_code
        strStatus:
          generator: core.enum_from_check
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblDroneFlightRequests:
      rows: 100
      columns:
        iPKDroneFlightRequestId:
          generator: core.uuid_v4
        iFKProjectId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblProjects.iPKProjectId
        dtScheduledDate:
          generator: core.timestamp_recent
        strFlightDetails:
          generator: core.lorem_short
        strStatus:
          generator: core.enum_from_check
        strCancellationComments:
          generator: india.phone
          pii:
            is_pii: true
            policy: synthetic
        iFKCancelledByUserMasterId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblDroneFlights:
      rows: 100
      columns:
        iPKDroneFlightId:
          generator: core.uuid_v4
        iFKDroneFlightRequestId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblDroneFlightRequests.iPKDroneFlightRequestId
        iFKProjectId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblProjects.iPKProjectId
        dtDateOfFlight:
          generator: core.timestamp_recent
        strImageUrl:
          generator: core.url_image
        strDuration:
          generator: core.lorem_short
        fDistance:
          generator: core.lorem_short
        iNumImagesCaptured:
          generator: core.lorem_short
        fMaxAltitude:
          generator: core.lorem_short
        fMaxSpeed:
          generator: core.lorem_short
        bObstacleAvoidance:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblOrthomosaicImages:
      rows: 100
      columns:
        iPKOrthomosaicImageId:
          generator: core.uuid_v4
        iFKDroneFlightId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblDroneFlights.iPKDroneFlightId
        iFKFileFormatMasterId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblFileFormatMaster.iPKFileFormatMasterId
        strFileUrl:
          generator: core.lorem_short
        strThumbnailUrl:
          generator: core.url_image
        iFileSizeBytes:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblReports:
      rows: 100
      columns:
        iPKReportId:
          generator: core.uuid_v4
        iFKProjectId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblProjects.iPKProjectId
        strName:
          generator: core.full_name
        strFileUrl:
          generator: core.lorem_short
        iFileSizeBytes:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblRoleMaster:
      rows: 10
      columns:
        iPKRoleMasterId:
          generator: core.uuid_v4
        strRoleName:
          generator: core.full_name
        strRoleDescription:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblThreeDModels:
      rows: 100
      columns:
        iPKThreeDModelId:
          generator: core.uuid_v4
        iFKDroneFlightId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblDroneFlights.iPKDroneFlightId
        iFKFileFormatMasterId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblFileFormatMaster.iPKFileFormatMasterId
        strFileUrl:
          generator: core.lorem_short
        strThumbnailUrl:
          generator: core.url_image
        iFileSizeBytes:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblAnnotations:
      rows: 100
      columns:
        iPKAnnotationId:
          generator: core.uuid_v4
        iFKOrthomosaicImageId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblOrthomosaicImages.iPKOrthomosaicImageId
        iFKThreeDModelId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblThreeDModels.iPKThreeDModelId
        fXCoord:
          generator: core.lorem_short
        fYCoord:
          generator: core.lorem_short
        fZCoord:
          generator: core.lorem_short
        strLabel:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblComments:
      rows: 100
      columns:
        iPKCommentId:
          generator: core.uuid_v4
        iFKAnnotationId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblAnnotations.iPKAnnotationId
        strComment:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblMeasurements:
      rows: 100
      columns:
        iPKMeasurementId:
          generator: core.uuid_v4
        iFKOrthomosaicImageId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblOrthomosaicImages.iPKOrthomosaicImageId
        iFKThreeDModelId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblThreeDModels.iPKThreeDModelId
        strType:
          generator: core.lorem_short
        fValue:
          generator: core.lorem_short
        strUnit:
          generator: core.lorem_short
        strCoordinatesJson:
          generator: core.lorem_short
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
    tblUserRoles:
      rows: 100
      columns:
        iPKUserRoleId:
          generator: core.uuid_v4
        iFKUserMasterId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        iFKRoleMasterId:
          generator: core.fk_reference
          do_not_invent: true
          references: tblRoleMaster.iPKRoleMasterId
        iCreatedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtCreatedDate:
          generator: core.timestamp_recent
        iModifiedBy:
          generator: core.fk_reference
          do_not_invent: true
          references: tblUserMaster.iPKUserMasterId
        dtModifiedDate:
          generator: core.timestamp_recent
        bLogicalDelete:
          generator: core.boolean_weighted
  relationships:
    - kind: rows_per_parent
      child: tblRoleMaster
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblFileFormatMaster
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblCustOrganizations
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblUserMaster
      parent: tblCustOrganizations
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblUserRoles
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblUserRoles
      parent: tblRoleMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblInvitationTokens
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblProjects
      parent: tblCustOrganizations
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblProjects
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblDroneFlightRequests
      parent: tblProjects
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblDroneFlightRequests
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblDroneFlights
      parent: tblDroneFlightRequests
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblDroneFlights
      parent: tblProjects
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblDroneFlights
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblOrthomosaicImages
      parent: tblDroneFlights
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblOrthomosaicImages
      parent: tblFileFormatMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblOrthomosaicImages
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblThreeDModels
      parent: tblDroneFlights
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblThreeDModels
      parent: tblFileFormatMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblThreeDModels
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblAnnotations
      parent: tblOrthomosaicImages
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblAnnotations
      parent: tblThreeDModels
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblAnnotations
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblComments
      parent: tblAnnotations
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblComments
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblMeasurements
      parent: tblOrthomosaicImages
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblMeasurements
      parent: tblThreeDModels
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblMeasurements
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblReports
      parent: tblProjects
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblReports
      parent: tblUserMaster
      mean: 5
      distribution: poisson
    - kind: rows_per_parent
      child: tblFileMetadata
      parent: tblUserMaster
      mean: 5
      distribution: poisson
