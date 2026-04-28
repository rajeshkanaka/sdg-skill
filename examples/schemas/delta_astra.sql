-- ============================================================
-- Delta Astra – Construction Management Platform
-- PostgreSQL DDL v8  (Firebase Auth + File Metadata)
--
-- Naming Conventions:
--   Tables   : "tbl<Name>", Master tables as "tbl<Name>Master"
--   PK       : "iPK<TableRef>Id"
--   FK       : "iFK<ReferencedEntity>Id"
--   Audit    : "iCreatedBy" | "dtCreatedDate" | "iModifiedBy" | "dtModifiedDate" | "bLogicalDelete"
--              ("iCreatedBy" / "iModifiedBy" are now UUID and act as the creator/modifier references)
--
-- Changelog:
--   v8 – Added "strFirebaseUid" to tblUserMaster (Firebase Auth integration)
--        Added tblFileMetadata (Firebase Storage file URL registry)
-- ============================================================
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
-- ============================================================
-- 1. "tblRoleMaster"  (Master / Seed Data)
-- ============================================================
CREATE TABLE "tblRoleMaster" (
    "iPKRoleMasterId"   UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "strRoleName"       VARCHAR(50)   NOT NULL UNIQUE,
    "strRoleDescription" TEXT,
    -- Audit (No default 'Admin' allowed since these are UUIDs; system seeds will pass NULL)
    "iCreatedBy"        UUID,
    "dtCreatedDate"     TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"       UUID,
    "dtModifiedDate"    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"    BOOLEAN       NOT NULL DEFAULT FALSE
);
INSERT INTO "tblRoleMaster" ("strRoleName", "strRoleDescription") VALUES
    ('Platform Admin',  'Full platform access – manages customer organizations and drone flight operations'),
    ('Customer Admin',  'Manages projects, users and drone flights within their customer organization'),
    ('Editor',          'Can create/edit projects and drone flights within their customer organization'),
    ('Viewer',          'Read-only access to projects and drone flights within their customer organization');
-- ============================================================
-- 2. "tblFileFormatMaster" (Master / Seed Data)
-- ============================================================
CREATE TABLE "tblFileFormatMaster" (
    "iPKFileFormatMasterId" UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "strFormatName"         VARCHAR(50)   NOT NULL UNIQUE,
    "strFormatDescription"  TEXT,
    -- Audit
    "iCreatedBy"            UUID,
    "dtCreatedDate"         TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"           UUID,
    "dtModifiedDate"        TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"        BOOLEAN       NOT NULL DEFAULT FALSE
);
INSERT INTO "tblFileFormatMaster" ("strFormatName", "strFormatDescription") VALUES
    ('GeoTIFF', 'Georeferenced Image File'),
    ('PNG',     'Portable Network Graphics'),
    ('LAS',     'LASer point cloud format'),
    ('LAZ',     'Compressed LAS format');
-- ============================================================
-- 3. "tblCustOrganizations"
-- ============================================================
CREATE TABLE "tblCustOrganizations" (
    "iPKCustOrganizationId"     UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "strCustName"               VARCHAR(255)  NOT NULL,
    "strImageUrl"               TEXT,
    "strDescription"            TEXT,
    "strAddressLine1"           VARCHAR(255),
    "strAddressLine2"           VARCHAR(255),
    "strCity"                   VARCHAR(100),
    "strCountry"                VARCHAR(100),
    "strPinCode"                VARCHAR(20),
    "strCustStatus"             VARCHAR(20)   NOT NULL DEFAULT 'Active'
                                              CHECK ("strCustStatus" IN ('Active', 'Inactive')),
    -- Audit
    "iCreatedBy"                UUID,
    "dtCreatedDate"             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"               UUID,
    "dtModifiedDate"            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"            BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblCustOrganizations_status_created"
    ON "tblCustOrganizations" ("strCustStatus", "dtCreatedDate")
    WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 4. "tblUserMaster"
-- ============================================================
CREATE TABLE "tblUserMaster" (
    "iPKUserMasterId"               UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKCustOrganizationId"         UUID          REFERENCES "tblCustOrganizations"("iPKCustOrganizationId") ON DELETE SET NULL,
    "strFirebaseUid"                VARCHAR(128)  UNIQUE,
    "strFirstName"                  VARCHAR(100)  NOT NULL,
    "strLastName"                   VARCHAR(100)  NOT NULL,
    "strEmail"                      VARCHAR(255)  NOT NULL UNIQUE,
    "strPhone"                      VARCHAR(30),
    "strPasswordHash"               VARCHAR(255),
    "strUserStatus"                 VARCHAR(20)   NOT NULL DEFAULT 'Pending'
                                                  CHECK ("strUserStatus" IN ('Pending', 'Active', 'Inactive')),
    "bIsRegistered"                 BOOLEAN       NOT NULL DEFAULT FALSE,
    -- Audit
    "iCreatedBy"                    UUID,
    "dtCreatedDate"                 TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"                   UUID,
    "dtModifiedDate"                TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"                BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblUserMaster_org"
    ON "tblUserMaster" ("iFKCustOrganizationId")
    WHERE "bLogicalDelete" = FALSE;
CREATE INDEX "idx_tblUserMaster_firebaseUid"
    ON "tblUserMaster" ("strFirebaseUid");
-- ============================================================
-- 5. "tblUserRoles"
-- ============================================================
CREATE TABLE "tblUserRoles" (
    "iPKUserRoleId"     UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKUserMasterId"   UUID          NOT NULL REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE CASCADE,
    "iFKRoleMasterId"   UUID          NOT NULL REFERENCES "tblRoleMaster"("iPKRoleMasterId") ON DELETE CASCADE,
    -- Audit
    "iCreatedBy"        UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"     TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"       UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"    BOOLEAN       NOT NULL DEFAULT FALSE,
    UNIQUE ("iFKUserMasterId", "iFKRoleMasterId")
);
-- ============================================================
-- 6. "tblInvitationTokens"
-- ============================================================
CREATE TABLE "tblInvitationTokens" (
    "iPKInvitationTokenId"  UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKUserMasterId"       UUID          NOT NULL REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE CASCADE,
    "strToken"              VARCHAR(512)  NOT NULL UNIQUE,
    "dtExpiresAt"           TIMESTAMPTZ   NOT NULL,
    "bIsUsed"               BOOLEAN       NOT NULL DEFAULT FALSE,
    -- Audit
    "iCreatedBy"            UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"         TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"           UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"        TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"        BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblInvitationTokens_token"
    ON "tblInvitationTokens" ("strToken");
-- ============================================================
-- 7. "tblProjects"
-- ============================================================
CREATE TABLE "tblProjects" (
    "iPKProjectId"                  UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKCustOrganizationId"         UUID          NOT NULL REFERENCES "tblCustOrganizations"("iPKCustOrganizationId") ON DELETE CASCADE,
    "strName"                       VARCHAR(255)  NOT NULL,
    "strDescription"                TEXT,
    "strSiteAddressLine1"           VARCHAR(255),
    "strSiteAddressLine2"           VARCHAR(255),
    "strCity"                       VARCHAR(100),
    "strCountry"                    VARCHAR(100),
    "strPinCode"                    VARCHAR(20),
    "strStatus"                     VARCHAR(20)   NOT NULL DEFAULT 'Active'
                                                  CHECK ("strStatus" IN ('Active', 'Inactive')),
    -- Audit acts as creator (Replaces iFKCreatedByUserMasterId)
    "iCreatedBy"                    UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"                 TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"                   UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"                TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"                BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblProjects_org_status_created"
    ON "tblProjects" ("iFKCustOrganizationId", "strStatus", "dtCreatedDate")
    WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 8. "tblDroneFlightRequests"
-- ============================================================
CREATE TABLE "tblDroneFlightRequests" (
    "iPKDroneFlightRequestId"     UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKProjectId"                UUID          NOT NULL REFERENCES "tblProjects"("iPKProjectId") ON DELETE CASCADE,
    "dtScheduledDate"             DATE          NOT NULL,
    "strFlightDetails"            TEXT,
    "strStatus"                   VARCHAR(20)   NOT NULL DEFAULT 'Submitted'
                                                CHECK ("strStatus" IN ('Submitted', 'InProgress', 'Complete', 'Cancelled')),
    "strCancellationComments"     TEXT,
    "iFKCancelledByUserMasterId"  UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    -- Audit acts as requester (Replaces iFKRequestedByUserMasterId)
    "iCreatedBy"                  UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"               TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"                 UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"              TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"              BOOLEAN       NOT NULL DEFAULT FALSE,
    CONSTRAINT "chk_dfr_cancel_comments"
        CHECK ("strStatus" <> 'Cancelled' OR "strCancellationComments" IS NOT NULL)
);
CREATE INDEX "idx_tblDroneFlightRequests_project_status"
    ON "tblDroneFlightRequests" ("iFKProjectId", "strStatus")
    WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 9. "tblDroneFlights"
-- ============================================================
CREATE TABLE "tblDroneFlights" (
    "iPKDroneFlightId"          UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKDroneFlightRequestId"   UUID          NOT NULL UNIQUE REFERENCES "tblDroneFlightRequests"("iPKDroneFlightRequestId") ON DELETE CASCADE,
    "iFKProjectId"              UUID          NOT NULL REFERENCES "tblProjects"("iPKProjectId") ON DELETE CASCADE,
    "dtDateOfFlight"            DATE          NOT NULL,
    "strImageUrl"               TEXT,
    "strDuration"               VARCHAR(50),
    "fDistance"                 DECIMAL(10,2),
    "iNumImagesCaptured"        INTEGER,
    "fMaxAltitude"              DECIMAL(10,2),
    "fMaxSpeed"                 DECIMAL(10,2),
    "bObstacleAvoidance"        BOOLEAN       NOT NULL DEFAULT FALSE,
    -- Audit
    "iCreatedBy"                UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"               UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"            BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblDroneFlights_project"
    ON "tblDroneFlights" ("iFKProjectId")
    WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 10. "tblOrthomosaicImages"  (2D)
-- ============================================================
CREATE TABLE "tblOrthomosaicImages" (
    "iPKOrthomosaicImageId"     UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKDroneFlightId"          UUID          NOT NULL REFERENCES "tblDroneFlights"("iPKDroneFlightId") ON DELETE CASCADE,
    "iFKFileFormatMasterId"     UUID          NOT NULL REFERENCES "tblFileFormatMaster"("iPKFileFormatMasterId") ON DELETE RESTRICT,
    "strFileUrl"                TEXT          NOT NULL,
    "strThumbnailUrl"           TEXT,
    "iFileSizeBytes"            BIGINT,
    -- Audit acts as uploader (Replaces iFKUploadedByUserMasterId)
    "iCreatedBy"                UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"               UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"            BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblOrthomosaicImages_flight"
    ON "tblOrthomosaicImages" ("iFKDroneFlightId")
    WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 11. "tblThreeDModels"  (3D)
-- ============================================================
CREATE TABLE "tblThreeDModels" (
    "iPKThreeDModelId"          UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKDroneFlightId"          UUID          NOT NULL REFERENCES "tblDroneFlights"("iPKDroneFlightId") ON DELETE CASCADE,
    "iFKFileFormatMasterId"     UUID          NOT NULL REFERENCES "tblFileFormatMaster"("iPKFileFormatMasterId") ON DELETE RESTRICT,
    "strFileUrl"                TEXT          NOT NULL,
    "strThumbnailUrl"           TEXT,
    "iFileSizeBytes"            BIGINT,
    -- Audit acts as uploader (Replaces iFKUploadedByUserMasterId)
    "iCreatedBy"                UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"               UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"            BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblThreeDModels_flight"
    ON "tblThreeDModels" ("iFKDroneFlightId")
    WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 12. "tblAnnotations"
-- ============================================================
CREATE TABLE "tblAnnotations" (
    "iPKAnnotationId"             UUID           PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKOrthomosaicImageId"       UUID           REFERENCES "tblOrthomosaicImages"("iPKOrthomosaicImageId") ON DELETE CASCADE,
    "iFKThreeDModelId"            UUID           REFERENCES "tblThreeDModels"("iPKThreeDModelId") ON DELETE CASCADE,
    "fXCoord"                     DECIMAL(15,6),
    "fYCoord"                     DECIMAL(15,6),
    "fZCoord"                     DECIMAL(15,6),  -- NULL for 2D annotations
    "strLabel"                    VARCHAR(255),
    -- Audit acts as annotator (Replaces iFKAnnotatedByUserMasterId)
    "iCreatedBy"                  UUID           REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"               TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    "iModifiedBy"                 UUID           REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"              TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    "bLogicalDelete"              BOOLEAN        NOT NULL DEFAULT FALSE,
    CONSTRAINT "chk_annotation_parent"
        CHECK (
            ("iFKOrthomosaicImageId" IS NOT NULL AND "iFKThreeDModelId" IS NULL)
            OR
            ("iFKOrthomosaicImageId" IS NULL     AND "iFKThreeDModelId" IS NOT NULL)
        )
);
CREATE INDEX "idx_tblAnnotations_ortho"
    ON "tblAnnotations" ("iFKOrthomosaicImageId") WHERE "bLogicalDelete" = FALSE;
CREATE INDEX "idx_tblAnnotations_3d"
    ON "tblAnnotations" ("iFKThreeDModelId")      WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 13. "tblComments"
-- ============================================================
CREATE TABLE "tblComments" (
    "iPKCommentId"              UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKAnnotationId"           UUID          NOT NULL REFERENCES "tblAnnotations"("iPKAnnotationId") ON DELETE CASCADE,
    "strComment"                TEXT          NOT NULL,
    -- Audit acts as poster (Replaces iFKPostedByUserMasterId)
    "iCreatedBy"                UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"               UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"            BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblComments_annotation"
    ON "tblComments" ("iFKAnnotationId", "dtCreatedDate")
    WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 14. "tblMeasurements"
-- ============================================================
CREATE TABLE "tblMeasurements" (
    "iPKMeasurementId"            UUID           PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKOrthomosaicImageId"       UUID           REFERENCES "tblOrthomosaicImages"("iPKOrthomosaicImageId") ON DELETE CASCADE,
    "iFKThreeDModelId"            UUID           REFERENCES "tblThreeDModels"("iPKThreeDModelId") ON DELETE CASCADE,
    "strType"                     VARCHAR(20)    NOT NULL
                                                 CHECK ("strType" IN ('Distance', 'Area', 'Volume')),
    "fValue"                      DECIMAL(15,4)  NOT NULL,
    "strUnit"                     VARCHAR(20)    NOT NULL,  -- 'm', 'm²', 'm³'
    "strCoordinatesJson"          JSONB          NOT NULL,  -- Array of coordinate points
    -- Audit acts as measurer (Replaces iFKMeasuredByUserMasterId)
    "iCreatedBy"                  UUID           REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"               TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    "iModifiedBy"                 UUID           REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"              TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    "bLogicalDelete"              BOOLEAN        NOT NULL DEFAULT FALSE,
    CONSTRAINT "chk_measurement_parent"
        CHECK (
            ("iFKOrthomosaicImageId" IS NOT NULL AND "iFKThreeDModelId" IS NULL)
            OR
            ("iFKOrthomosaicImageId" IS NULL     AND "iFKThreeDModelId" IS NOT NULL)
        )
);
CREATE INDEX "idx_tblMeasurements_ortho"
    ON "tblMeasurements" ("iFKOrthomosaicImageId") WHERE "bLogicalDelete" = FALSE;
CREATE INDEX "idx_tblMeasurements_3d"
    ON "tblMeasurements" ("iFKThreeDModelId")      WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 15. "tblReports"
-- ============================================================
CREATE TABLE "tblReports" (
    "iPKReportId"               UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "iFKProjectId"              UUID          NOT NULL REFERENCES "tblProjects"("iPKProjectId") ON DELETE CASCADE,
    "strName"                   VARCHAR(255)  NOT NULL,
    "strFileUrl"                TEXT          NOT NULL,
    "iFileSizeBytes"            BIGINT,
    -- Audit acts as uploader (Replaces iFKUploadedByUserMasterId)
    "iCreatedBy"                UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"               UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"            BOOLEAN       NOT NULL DEFAULT FALSE
);
CREATE INDEX "idx_tblReports_project"
    ON "tblReports" ("iFKProjectId")
    WHERE "bLogicalDelete" = FALSE;
-- ============================================================
-- 16. "tblFileMetadata"  (Firebase Storage file registry)
-- ============================================================
CREATE TABLE "tblFileMetadata" (
    "iPKFileMetadataId"     UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    "strFileName"           VARCHAR(255)  NOT NULL,
    "strFileUrl"            TEXT          NOT NULL,
    "strFileType"           VARCHAR(50)   NOT NULL,
    "iFileSizeBytes"        BIGINT,
    "strModule"             VARCHAR(100),
    "strReferenceId"        UUID,
    "iFKUploadedBy"         UUID          NOT NULL REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE RESTRICT,
    -- Audit
    "iCreatedBy"            UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtCreatedDate"         TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "iModifiedBy"           UUID          REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    "dtModifiedDate"        TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    "bLogicalDelete"        BOOLEAN       NOT NULL DEFAULT FALSE,
    CONSTRAINT "chk_tblFileMetadata_strFileUrl_domain"
        CHECK (
            "strFileUrl" LIKE 'https://firebasestorage.googleapis.com/%'
            OR "strFileUrl" LIKE 'https://storage.googleapis.com/%'
        ),
    CONSTRAINT "chk_tblFileMetadata_strFileType"
        CHECK ("strFileType" IN ('mp4', 'mov', 'pdf', 'tif', 'tiff', 'obj', 'jpg', 'jpeg', 'png'))
);
CREATE INDEX "idx_tblFileMetadata_uploadedBy"
    ON "tblFileMetadata" ("iFKUploadedBy");
CREATE INDEX "idx_tblFileMetadata_module_ref"
    ON "tblFileMetadata" ("strModule", "strReferenceId");
-- ============================================================
-- ADD FOREIGN KEYS FOR EARLY TABLES (To avoid circular references during creation)
-- ============================================================
ALTER TABLE "tblRoleMaster"
    ADD CONSTRAINT "fk_tblRoleMaster_createdby"  FOREIGN KEY ("iCreatedBy")  REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    ADD CONSTRAINT "fk_tblRoleMaster_modifiedby" FOREIGN KEY ("iModifiedBy") REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL;
ALTER TABLE "tblFileFormatMaster"
    ADD CONSTRAINT "fk_tblFileFormatMaster_createdby"  FOREIGN KEY ("iCreatedBy")  REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    ADD CONSTRAINT "fk_tblFileFormatMaster_modifiedby" FOREIGN KEY ("iModifiedBy") REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL;
ALTER TABLE "tblCustOrganizations"
    ADD CONSTRAINT "fk_tblCustOrganizations_createdby"  FOREIGN KEY ("iCreatedBy")  REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    ADD CONSTRAINT "fk_tblCustOrganizations_modifiedby" FOREIGN KEY ("iModifiedBy") REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL;
ALTER TABLE "tblUserMaster"
    ADD CONSTRAINT "fk_tblUserMaster_createdby"  FOREIGN KEY ("iCreatedBy")  REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL,
    ADD CONSTRAINT "fk_tblUserMaster_modifiedby" FOREIGN KEY ("iModifiedBy") REFERENCES "tblUserMaster"("iPKUserMasterId") ON DELETE SET NULL;
-- ============================================================
-- AUTO-UPDATE TRIGGER
-- ============================================================
CREATE OR REPLACE FUNCTION "fn_set_modified_date"()
RETURNS TRIGGER AS $$
BEGIN
    NEW."dtModifiedDate" = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER "trg_tblRoleMaster_modified"          BEFORE UPDATE ON "tblRoleMaster"          FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblFileFormatMaster_modified"    BEFORE UPDATE ON "tblFileFormatMaster"    FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblCustOrganizations_modified"   BEFORE UPDATE ON "tblCustOrganizations"   FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblUserMaster_modified"          BEFORE UPDATE ON "tblUserMaster"          FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblUserRoles_modified"           BEFORE UPDATE ON "tblUserRoles"           FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblInvitationTokens_modified"    BEFORE UPDATE ON "tblInvitationTokens"    FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblProjects_modified"            BEFORE UPDATE ON "tblProjects"            FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblDroneFlightRequests_modified" BEFORE UPDATE ON "tblDroneFlightRequests" FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblDroneFlights_modified"        BEFORE UPDATE ON "tblDroneFlights"        FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblOrthomosaicImages_modified"   BEFORE UPDATE ON "tblOrthomosaicImages"   FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblThreeDModels_modified"        BEFORE UPDATE ON "tblThreeDModels"        FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblAnnotations_modified"         BEFORE UPDATE ON "tblAnnotations"         FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblComments_modified"            BEFORE UPDATE ON "tblComments"            FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblMeasurements_modified"        BEFORE UPDATE ON "tblMeasurements"        FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblReports_modified"             BEFORE UPDATE ON "tblReports"             FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
CREATE TRIGGER "trg_tblFileMetadata_modified"        BEFORE UPDATE ON "tblFileMetadata"        FOR EACH ROW EXECUTE FUNCTION "fn_set_modified_date"();
