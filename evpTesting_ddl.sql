--
-- PostgreSQL database dump
--


-- Dumped from database version 18.1 (Debian 18.1-1.pgdg13+2)
-- Dumped by pg_dump version 18.1 (Debian 18.1-1.pgdg13+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: SCHEMA "public"; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA "public" IS 'standard public schema';


--
-- Name: enum_attest_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_attest_status" AS ENUM (
    'pending',
    'review',
    'completed',
    'attest'
);


--
-- Name: enum_attest_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_attest_type" AS ENUM (
    'NewCnstrBorrower',
    'NewCnstrBuilder',
    'ExistingCnstr'
);


--
-- Name: enum_event_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_event_type" AS ENUM (
    'notification',
    'job'
);


--
-- Name: enum_insp_class; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_insp_class" AS ENUM (
    'Ext',
    'IntExt',
    'IntExt2',
    'IntExtSktch',
    'CnstrInProg',
    'VcntLnd',
    'IntOpt',
    'Comm',
    'DtldRes',
    'IntExtComm',
    'DtldResIntOpt'
);


--
-- Name: enum_insp_hist_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_insp_hist_type" AS ENUM (
    'NEW',
    'EDIT',
    'SEND',
    'SUBMIT',
    'REJECT',
    'TIMEOUT',
    'COMPLETE'
);


--
-- Name: enum_insp_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_insp_status" AS ENUM (
    'pending',
    'review',
    'completed'
);


--
-- Name: enum_inspctr_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_inspctr_type" AS ENUM (
    'Appraiser',
    'Contractor',
    'Inspector',
    'Lender Staff',
    'Home Owner',
    'Broker'
);


--
-- Name: enum_job_scheduler_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_job_scheduler_status" AS ENUM (
    'unscheduled',
    'scheduled'
);


--
-- Name: enum_loan_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_loan_type" AS ENUM (
    'Construction',
    'HELOC',
    'Purchase',
    'Refinance',
    'Other'
);


--
-- Name: enum_notification_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_notification_type" AS ENUM (
    'real_time',
    'scheduled'
);


--
-- Name: enum_qstn_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_qstn_type" AS ENUM (
    'TXT',
    'NUM',
    'SEL',
    'MSEL'
);


--
-- Name: enum_text_message_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE "public"."enum_text_message_status" AS ENUM (
    'success',
    'failed'
);


--
-- Name: delete_inspections_by_user_org("text"[], "text"); Type: PROCEDURE; Schema: public; Owner: -
--

CREATE PROCEDURE "public"."delete_inspections_by_user_org"(IN "user_emails" "text"[], IN "excluded_org" "text")
    LANGUAGE "plpgsql"
    AS $$
DECLARE
    current_email text;
    current_organization text;
BEGIN
    FOR current_email, current_organization IN 
        SELECT u.email, o.name 
        FROM users u
        JOIN user_organizations uo ON u.id = uo.user_id
        JOIN organizations o ON uo.organization_id = o.id
        WHERE u.email = ANY(user_emails) 
              AND o.name != excluded_org
    LOOP
        DELETE FROM images
        WHERE inspection_id IN 
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM insp_hist ih
        WHERE insp_id IN
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM ar_inv_bind aib
        WHERE insp_id IN
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM entries e
        WHERE inspection_id IN 
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM qstn_ans
        WHERE insp_id IN
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM qstn_ans_choice
        WHERE insp_id IN
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM question_choices
        WHERE insp_id IN
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM inspection_foxy_ai_details
        WHERE inspection_id IN 
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM inspections
        WHERE id IN 
            (SELECT i.id
             FROM inspections i
             JOIN users u ON i.created_by = u.id
             JOIN organizations o ON i.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM ar_inv_bind aib
        WHERE aib.insp_id IN 
            (SELECT id
             FROM inspections i
             WHERE loan_id IN 
                 (SELECT l.id
                  FROM loans l
                  JOIN users u ON l.created_by = u.id
                  JOIN organizations o ON l.organization_id = o.id
                  WHERE u.email = current_email AND o.name = current_organization)
            );

        DELETE FROM inspection_foxy_ai_details
        WHERE inspection_id IN 
            (SELECT id
             FROM inspections i
             WHERE loan_id IN 
                 (SELECT l.id
                  FROM loans l
                  JOIN users u ON l.created_by = u.id
                  JOIN organizations o ON l.organization_id = o.id
                  WHERE u.email = current_email AND o.name = current_organization)
            );

        DELETE FROM question_choices
        WHERE insp_id IN (
            SELECT id
            FROM inspections i
            WHERE loan_id IN (
                SELECT l.id
                FROM loans l
                JOIN users u ON l.created_by = u.id
                JOIN organizations o ON l.organization_id = o.id
                WHERE u.email = current_email
                AND o.name = current_organization
            )
        );

        DELETE FROM inspections
        WHERE loan_id IN 
            (SELECT l.id
             FROM loans l
             JOIN users u ON l.created_by = u.id
             JOIN organizations o ON l.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM loan_line_items
        WHERE assoc_id IN 
            (SELECT l.id
             FROM loans l
             JOIN users u ON l.created_by = u.id
             JOIN organizations o ON l.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

        DELETE FROM loans
        WHERE id IN 
            (SELECT l.id
             FROM loans l
             JOIN users u ON l.created_by = u.id
             JOIN organizations o ON l.organization_id = o.id
             WHERE u.email = current_email AND o.name = current_organization);

    END LOOP;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = "heap";

--
-- Name: API_Execution_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."API_Execution_log" (
    "id" integer NOT NULL,
    "client_id" character varying,
    "http_method" character varying,
    "request_url" character varying,
    "client_ip_address" character varying,
    "request_payload" "jsonb",
    "response_status_code" integer,
    "response_payload" "jsonb",
    "created_at" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    "error_message" character varying,
    "updated_by" character varying,
    "updated_at" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    "additional_info" "jsonb"
);


--
-- Name: API_Execution_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."API_Execution_log_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: API_Execution_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."API_Execution_log_id_seq" OWNED BY "public"."API_Execution_log"."id";


--
-- Name: allocation_template_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."allocation_template_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: allocation_template; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."allocation_template" (
    "id" integer DEFAULT "nextval"('"public"."allocation_template_id_seq"'::"regclass") NOT NULL,
    "template_name" character varying(100) NOT NULL,
    "organization_id" integer NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone DEFAULT "now"() NOT NULL
);


--
-- Name: allocation_template_line_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."allocation_template_line_items_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: allocation_template_line_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."allocation_template_line_items" (
    "id" integer DEFAULT "nextval"('"public"."allocation_template_line_items_id_seq"'::"regclass") NOT NULL,
    "allocation_name" character varying(100) NOT NULL,
    "allocation" integer NOT NULL,
    "sort_order" integer NOT NULL,
    "allocation_template_id" integer NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone DEFAULT "now"() NOT NULL
);


--
-- Name: ar_bill_rate; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."ar_bill_rate" (
    "id" integer NOT NULL,
    "label" character varying(255) DEFAULT ''::character varying NOT NULL,
    "rate_waiv" numeric(9,2) DEFAULT 0 NOT NULL,
    "rate_vtool" numeric(9,2) DEFAULT 0 NOT NULL,
    "dt_created" timestamp without time zone DEFAULT "now"() NOT NULL,
    "billing_config" "jsonb" DEFAULT '{}'::"jsonb" NOT NULL,
    "active" boolean DEFAULT true NOT NULL
);


--
-- Name: ar_bill_rate_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."ar_bill_rate_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ar_bill_rate_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."ar_bill_rate_id_seq" OWNED BY "public"."ar_bill_rate"."id";


--
-- Name: ar_inv; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."ar_inv" (
    "id" integer NOT NULL,
    "org_id" integer NOT NULL,
    "rate_id" integer NOT NULL,
    "dt_created" timestamp without time zone DEFAULT "now"() NOT NULL,
    "dt_due" "date" NOT NULL,
    "dt_paid" timestamp without time zone,
    "dt_void" timestamp without time zone,
    "adjustment" numeric(9,2) DEFAULT 0 NOT NULL,
    "notes" character varying(16384) DEFAULT ''::character varying NOT NULL,
    "dt_printed" "date"
);


--
-- Name: ar_inv_bind; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."ar_inv_bind" (
    "ar_id" integer NOT NULL,
    "insp_id" integer,
    "vtool_id" integer,
    "fee" numeric(9,2) NOT NULL,
    "descr" character varying(128) DEFAULT ''::character varying NOT NULL,
    "comment" character varying DEFAULT ''::character varying NOT NULL,
    "attest_id" integer
);


--
-- Name: ar_inv_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."ar_inv_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ar_inv_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."ar_inv_id_seq" OWNED BY "public"."ar_inv"."id";


--
-- Name: ar_itm_vtool; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."ar_itm_vtool" (
    "id" integer NOT NULL,
    "org_id" integer NOT NULL,
    "query_id" character varying(22) NOT NULL,
    "dt_created" timestamp without time zone NOT NULL,
    "address" character varying(100) DEFAULT ''::character varying NOT NULL,
    "inv_id" integer,
    "report_type" character varying(100) DEFAULT 'Change_me'::character varying NOT NULL,
    "product_type" character varying(255) DEFAULT 'Evaluation'::character varying NOT NULL,
    "previous_product_type" character varying(255) DEFAULT ''::character varying NOT NULL,
    "requester_id" integer
);


--
-- Name: ar_itm_vtool_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."ar_itm_vtool_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ar_itm_vtool_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."ar_itm_vtool_id_seq" OWNED BY "public"."ar_itm_vtool"."id";


--
-- Name: attestation_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."attestation_documents" (
    "id" integer NOT NULL,
    "attestation_id" integer NOT NULL,
    "user_id" integer NOT NULL,
    "file" character varying(255) NOT NULL,
    "type" character varying(10) NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL
);


--
-- Name: attestation_documents_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."attestation_documents_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: attestation_documents_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."attestation_documents_id_seq" OWNED BY "public"."attestation_documents"."id";


--
-- Name: attestation_templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."attestation_templates" (
    "id" integer NOT NULL,
    "name" character varying(255) NOT NULL,
    "type" "public"."enum_attest_type" NOT NULL,
    "meta_data" "jsonb" NOT NULL
);


--
-- Name: attestation_templates_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."attestation_templates_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: attestation_templates_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."attestation_templates_id_seq" OWNED BY "public"."attestation_templates"."id";


--
-- Name: attestations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."attestations" (
    "id" integer NOT NULL,
    "type" "public"."enum_attest_type" NOT NULL,
    "status" "public"."enum_attest_status" DEFAULT 'pending'::"public"."enum_attest_status" NOT NULL,
    "additional_data" "jsonb" NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    "updated_at" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    "tomb" boolean DEFAULT false NOT NULL,
    "attester_id" integer,
    "attested_at" timestamp without time zone
);


--
-- Name: attestations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."attestations_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: attestations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."attestations_id_seq" OWNED BY "public"."attestations"."id";


--
-- Name: entries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."entries" (
    "id" integer NOT NULL,
    "inspection_id" integer NOT NULL,
    "loan_line_item_id" integer NOT NULL,
    "allocation" numeric(5,2) DEFAULT 0 NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL
);


--
-- Name: entries_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."entries_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: entries_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."entries_id_seq" OWNED BY "public"."entries"."id";


--
-- Name: event_status_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."event_status_log" (
    "id" integer NOT NULL,
    "order_id" character varying(255) NOT NULL,
    "loan_id" integer NOT NULL,
    "inspection_id" integer NOT NULL,
    "event" character varying(255) NOT NULL,
    "client_id" character varying,
    "notify_url" character varying,
    "http_method" character varying,
    "request_payload" "jsonb",
    "response_status_code" integer,
    "response_payload" "jsonb",
    "created_at" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    "updated_at" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    "additional_info" "jsonb",
    "event_status" character varying(255) DEFAULT ''::character varying,
    "attestation_id" integer
);


--
-- Name: events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."events" (
    "id" integer NOT NULL,
    "event_name" character varying NOT NULL,
    "description" character varying,
    "channels" json NOT NULL,
    "service_api" character varying,
    "config" "jsonb",
    "created_by" integer,
    "updated_by" integer,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "tomb" boolean DEFAULT false NOT NULL,
    "additional_info" "jsonb",
    "event_type" "public"."enum_event_type" DEFAULT 'notification'::"public"."enum_event_type" NOT NULL
);


--
-- Name: events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."events_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."events_id_seq" OWNED BY "public"."events"."id";


--
-- Name: goose_db_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."goose_db_version" (
    "id" integer NOT NULL,
    "version_id" bigint NOT NULL,
    "is_applied" boolean NOT NULL,
    "tstamp" timestamp without time zone DEFAULT "now"()
);


--
-- Name: goose_db_version_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."goose_db_version_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: goose_db_version_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."goose_db_version_id_seq" OWNED BY "public"."goose_db_version"."id";


--
-- Name: image_comments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."image_comments" (
    "id" integer NOT NULL,
    "assoc_id" integer NOT NULL,
    "user_id" integer NOT NULL,
    "body" "text" NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL
);


--
-- Name: image_comments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."image_comments_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: image_comments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."image_comments_id_seq" OWNED BY "public"."image_comments"."id";


--
-- Name: images; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."images" (
    "id" integer NOT NULL,
    "inspection_id" integer NOT NULL,
    "user_id" integer NOT NULL,
    "file" character varying(255) NOT NULL,
    "latitude" double precision,
    "longitude" double precision,
    "notes" character varying(255),
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL,
    "type" character varying(255) DEFAULT ''::character varying NOT NULL,
    "key" integer NOT NULL,
    "estimated_address" character varying(255),
    "image_key" integer
);


--
-- Name: images_bk; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."images_bk" (
    "id" integer,
    "inspection_id" integer,
    "user_id" integer,
    "file" character varying(255),
    "latitude" double precision,
    "longitude" double precision,
    "notes" character varying(255),
    "inserted_at" timestamp without time zone,
    "updated_at" timestamp without time zone,
    "type" character varying(255),
    "key" integer,
    "estimated_address" character varying(255),
    "image_key" integer
);


--
-- Name: images_bk_24jan24; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."images_bk_24jan24" (
    "id" integer,
    "inspection_id" integer,
    "user_id" integer,
    "file" character varying(255),
    "latitude" double precision,
    "longitude" double precision,
    "notes" character varying(255),
    "inserted_at" timestamp without time zone,
    "updated_at" timestamp without time zone,
    "type" character varying(255),
    "key" integer,
    "estimated_address" character varying(255),
    "image_key" integer
);


--
-- Name: images_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."images_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: images_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."images_id_seq" OWNED BY "public"."images"."id";


--
-- Name: insp_hist_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."insp_hist_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: insp_hist; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."insp_hist" (
    "id" integer DEFAULT "nextval"('"public"."insp_hist_seq"'::"regclass") NOT NULL,
    "insp_id" integer NOT NULL,
    "insp_usr_id" integer NOT NULL,
    "mod_usr_id" integer,
    "action_at" timestamp without time zone NOT NULL,
    "type" "public"."enum_insp_hist_type" DEFAULT 'NEW'::"public"."enum_insp_hist_type" NOT NULL,
    "json_changeset" "jsonb"
);


--
-- Name: inspection_event_status_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."inspection_event_status_log_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: inspection_event_status_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."inspection_event_status_log_id_seq" OWNED BY "public"."event_status_log"."id";


--
-- Name: inspection_foxy_ai_details; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."inspection_foxy_ai_details" (
    "inspection_id" integer NOT NULL,
    "foxy_data" "jsonb" DEFAULT '{}'::"jsonb",
    "status" boolean DEFAULT false,
    "created_at" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    "start_time" timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    "responded_at" timestamp without time zone,
    "response_time" bigint
);


--
-- Name: inspections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."inspections" (
    "id" integer NOT NULL,
    "organization_id" integer NOT NULL,
    "loan_id" integer NOT NULL,
    "inspector_id" integer NOT NULL,
    "created_by" integer NOT NULL,
    "fee" numeric(12,2) DEFAULT 0 NOT NULL,
    "instructions" "text",
    "due_at" timestamp without time zone DEFAULT ("now"() + '2 days'::interval) NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL,
    "sent_at" timestamp without time zone,
    "scheduled_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "completed_at" timestamp without time zone,
    "completed_by" integer,
    "submitted_at" timestamp without time zone,
    "insp_cls" "public"."enum_insp_class",
    "inspector_type" "public"."enum_inspctr_type" NOT NULL,
    "status" "public"."enum_insp_status" DEFAULT 'pending'::"public"."enum_insp_status" NOT NULL,
    "tomb" boolean DEFAULT false NOT NULL,
    "do_notify" boolean DEFAULT false NOT NULL,
    "inv_id" integer,
    "sms_status" character varying(10) DEFAULT NULL::character varying,
    "sms_retry_count" integer DEFAULT 0,
    "creator_email" character varying(225) DEFAULT ''::character varying,
    "foxy_ai_report" boolean DEFAULT false,
    "offline" boolean DEFAULT false,
    "insp_client_emails" character varying DEFAULT ''::character varying NOT NULL,
    "query_id" character varying(22) DEFAULT ''::character varying NOT NULL,
    "attestation_id" integer
);


--
-- Name: inspections_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."inspections_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: inspections_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."inspections_id_seq" OWNED BY "public"."inspections"."id";


--
-- Name: job_scheduler; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."job_scheduler" (
    "id" integer NOT NULL,
    "event_id" integer NOT NULL,
    "description" character varying(255) NOT NULL,
    "status" "public"."enum_job_scheduler_status" DEFAULT 'unscheduled'::"public"."enum_job_scheduler_status" NOT NULL,
    "config" "jsonb" NOT NULL,
    "last_run" timestamp with time zone,
    "next_run" timestamp with time zone,
    "tomb" boolean DEFAULT false NOT NULL,
    "created_by" integer,
    "updated_by" integer,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone DEFAULT "now"() NOT NULL
);


--
-- Name: job_scheduler_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."job_scheduler_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: job_scheduler_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."job_scheduler_id_seq" OWNED BY "public"."job_scheduler"."id";


--
-- Name: job_scheduler_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."job_scheduler_logs" (
    "id" integer NOT NULL,
    "job_scheduler_id" integer NOT NULL,
    "run_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "status" character varying NOT NULL,
    "error_message" "text",
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone DEFAULT "now"() NOT NULL
);


--
-- Name: job_scheduler_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."job_scheduler_logs_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: job_scheduler_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."job_scheduler_logs_id_seq" OWNED BY "public"."job_scheduler_logs"."id";


--
-- Name: lenders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."lenders" (
    "id" bigint NOT NULL,
    "name" character varying(255) NOT NULL,
    "addr1" character varying(255) NOT NULL,
    "addr2" character varying(255),
    "city" character varying(255) NOT NULL,
    "state" character varying(3) NOT NULL,
    "zip" character varying(10) NOT NULL,
    "phone" character varying(21)
);


--
-- Name: lenders_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."lenders_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: lenders_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."lenders_id_seq" OWNED BY "public"."lenders"."id";


--
-- Name: loan_line_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."loan_line_items" (
    "id" integer NOT NULL,
    "assoc_id" integer NOT NULL,
    "name" character varying(255) NOT NULL,
    "allocation" numeric(5,2) DEFAULT 0 NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL
);


--
-- Name: loans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."loans" (
    "id" integer NOT NULL,
    "organization_id" integer NOT NULL,
    "file_id" character varying(255) NOT NULL,
    "address" character varying(255) NOT NULL,
    "description" character varying(255) DEFAULT ''::character varying NOT NULL,
    "city" character varying(255) NOT NULL,
    "state" character varying(255) NOT NULL,
    "zip" character varying(255) NOT NULL,
    "amount" numeric(12,2) DEFAULT 0 NOT NULL,
    "created_by" integer NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL,
    "type" "public"."enum_loan_type" NOT NULL,
    "borrower" character varying(255) DEFAULT ''::character varying NOT NULL,
    "estimated_address" character varying(255),
    "estimated_latitude" double precision,
    "estimated_longitude" double precision,
    "tomb" boolean DEFAULT false NOT NULL,
    "lender_id" bigint,
    "loan_format" character varying(100) DEFAULT 'Disbursement'::character varying,
    "template_id" integer DEFAULT 0,
    "loan_officer_id" integer,
    "is_billed" boolean DEFAULT false NOT NULL,
    "external" boolean DEFAULT false,
    "is_archived" boolean DEFAULT false
);


--
-- Name: loan_disbursement_details; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW "public"."loan_disbursement_details" AS
 SELECT "lli"."assoc_id" AS "loan_id",
    "lli"."id" AS "line_item_id",
    "lli"."name",
    "lli"."allocation",
    COALESCE("ent"."fulfillment", (0)::numeric) AS "fulfillment",
    "round"((((COALESCE("ent"."fulfillment", (0)::numeric) * "lli"."allocation") * "loans"."amount") * 0.0001), 2) AS "disbursement",
    "loans"."amount"
   FROM (("public"."loan_line_items" "lli"
     JOIN "public"."loans" ON ((("lli"."assoc_id" = "loans"."id") AND (("loans"."type")::"text" = 'Construction'::"text"))))
     LEFT JOIN ( SELECT "entries"."loan_line_item_id",
            "sum"("entries"."allocation") AS "fulfillment"
           FROM "public"."entries"
          GROUP BY "entries"."loan_line_item_id") "ent" ON (("ent"."loan_line_item_id" = "lli"."id")))
  ORDER BY ("lli"."name" COLLATE "C");


--
-- Name: loan_disbursement_totals; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW "public"."loan_disbursement_totals" AS
 SELECT "lli"."assoc_id" AS "loan_id",
    "sum"("round"((((COALESCE("ent"."fulfillment", (0)::numeric) * "lli"."allocation") * "loans"."amount") * 0.0001), 2)) AS "disbursement"
   FROM (("public"."loan_line_items" "lli"
     JOIN "public"."loans" ON ((("lli"."assoc_id" = "loans"."id") AND (("loans"."type")::"text" = 'Construction'::"text"))))
     LEFT JOIN ( SELECT "entries"."loan_line_item_id",
            "sum"("entries"."allocation") AS "fulfillment"
           FROM "public"."entries"
          GROUP BY "entries"."loan_line_item_id") "ent" ON (("ent"."loan_line_item_id" = "lli"."id")))
  GROUP BY "lli"."assoc_id"
  ORDER BY "lli"."assoc_id";


--
-- Name: loan_inspection_counts; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW "public"."loan_inspection_counts" AS
 SELECT "loan_id",
    "sum"(
        CASE
            WHEN ("status" = 'pending'::"public"."enum_insp_status") THEN 1
            ELSE 0
        END) AS "pending",
    "sum"(
        CASE
            WHEN ("status" = 'review'::"public"."enum_insp_status") THEN 1
            ELSE 0
        END) AS "review",
    "sum"(
        CASE
            WHEN ("status" = 'completed'::"public"."enum_insp_status") THEN 1
            ELSE 0
        END) AS "completed"
   FROM "public"."inspections"
  GROUP BY "loan_id"
  ORDER BY "loan_id";


--
-- Name: loan_line_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."loan_line_items_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: loan_line_items_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."loan_line_items_id_seq" OWNED BY "public"."loan_line_items"."id";


--
-- Name: loans_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."loans_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: loans_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."loans_id_seq" OWNED BY "public"."loans"."id";


--
-- Name: notification_execution_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."notification_execution_log" (
    "id" integer NOT NULL,
    "notification_id" integer NOT NULL,
    "channel" character varying NOT NULL,
    "execution_time" timestamp without time zone NOT NULL,
    "status" character varying NOT NULL,
    "error_message" character varying,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone DEFAULT "now"() NOT NULL
);


--
-- Name: notification_execution_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."notification_execution_log_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notification_execution_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."notification_execution_log_id_seq" OWNED BY "public"."notification_execution_log"."id";


--
-- Name: notification_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."notification_logs" (
    "id" integer NOT NULL,
    "notification_id" integer NOT NULL,
    "message_body" character varying,
    "channel" character varying NOT NULL,
    "status" character varying NOT NULL,
    "error_message" character varying,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone DEFAULT "now"() NOT NULL
);


--
-- Name: notification_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."notification_logs_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notification_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."notification_logs_id_seq" OWNED BY "public"."notification_logs"."id";


--
-- Name: notifications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."notifications" (
    "id" integer NOT NULL,
    "event_id" integer NOT NULL,
    "channels" json NOT NULL,
    "status" character varying NOT NULL,
    "type" "public"."enum_notification_type",
    "source_system" character varying,
    "created_by" integer,
    "updated_by" integer,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "tomb" boolean DEFAULT false NOT NULL,
    "notification_name" character varying
);


--
-- Name: notifications_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."notifications_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notifications_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."notifications_id_seq" OWNED BY "public"."notifications"."id";


--
-- Name: org_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."org_config" (
    "org_id" integer NOT NULL,
    "additional_info" "jsonb" DEFAULT '{}'::"jsonb" NOT NULL,
    "ext_api_config" "jsonb" DEFAULT '{}'::"jsonb" NOT NULL
);


--
-- Name: organization_inspectors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."organization_inspectors" (
    "id" integer NOT NULL,
    "organization_id" integer NOT NULL,
    "user_id" integer NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL
);


--
-- Name: organization_inspectors_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."organization_inspectors_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: organization_inspectors_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."organization_inspectors_id_seq" OWNED BY "public"."organization_inspectors"."id";


--
-- Name: organization_line_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."organization_line_items" (
    "id" integer NOT NULL,
    "assoc_id" integer NOT NULL,
    "name" character varying(255) NOT NULL,
    "allocation" numeric(5,2) DEFAULT 0 NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL
);


--
-- Name: organization_line_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."organization_line_items_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: organization_line_items_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."organization_line_items_id_seq" OWNED BY "public"."organization_line_items"."id";


--
-- Name: organization_timeouts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."organization_timeouts" (
    "organization_id" integer NOT NULL,
    "inspector_type" "public"."enum_inspctr_type" NOT NULL,
    "hours_to_complete" integer DEFAULT 24 NOT NULL,
    "fallback_user" integer NOT NULL,
    CONSTRAINT "organization_timeouts_hours_to_complete_check" CHECK (("hours_to_complete" > 0))
);


--
-- Name: organizations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."organizations" (
    "id" integer NOT NULL,
    "name" character varying(255) NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL,
    "billing_email" character varying(255),
    "active" boolean DEFAULT false NOT NULL,
    "notify_url" character varying(4096) DEFAULT NULL::character varying,
    "notify_emails" character varying(4096) DEFAULT ''::character varying NOT NULL,
    "bill_phone" character varying(100) DEFAULT ''::character varying NOT NULL,
    "bill_addr" character varying(100) DEFAULT ''::character varying NOT NULL,
    "bill_city" character varying(100) DEFAULT ''::character varying NOT NULL,
    "bill_state" character varying(100) DEFAULT ''::character varying NOT NULL,
    "bill_zip" character varying(100) DEFAULT ''::character varying NOT NULL,
    "bill_rate" integer DEFAULT 100 NOT NULL,
    "bill_days_due" smallint DEFAULT 10 NOT NULL,
    "bill_send_pref" character(1) DEFAULT 'M'::"bpchar" NOT NULL,
    "price_plan" character varying(100) DEFAULT 1,
    "billing_activate" boolean DEFAULT false NOT NULL,
    "disable_signature" boolean DEFAULT false NOT NULL,
    "enable_qualcond" boolean DEFAULT true NOT NULL,
    "auth0_org_id" character varying(255) DEFAULT ''::character varying,
    "max_avm_fastr_deviation" numeric(9,2) DEFAULT 20.00 NOT NULL,
    "allowed_green_deviation" numeric(9,2) DEFAULT 10.00 NOT NULL,
    "communication_address" "jsonb" DEFAULT '{}'::"jsonb" NOT NULL,
    "enable_insp_reminder" boolean DEFAULT false NOT NULL,
    "enable_avm_value" boolean DEFAULT true,
    CONSTRAINT "organizations_bill_send_pref_check" CHECK (("bill_send_pref" = ANY (ARRAY['M'::"bpchar", 'E'::"bpchar"])))
);


--
-- Name: organizations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."organizations_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: organizations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."organizations_id_seq" OWNED BY "public"."organizations"."id";


--
-- Name: seq_qstn_id; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."seq_qstn_id"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: qstn; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."qstn" (
    "qid" integer DEFAULT "nextval"('"public"."seq_qstn_id"'::"regclass") NOT NULL,
    "sz_qstn" character varying(4096) NOT NULL,
    "e_type" "public"."enum_qstn_type" NOT NULL,
    "b_show" boolean DEFAULT true NOT NULL,
    "n_ord" integer NOT NULL,
    "mask_inspctr_type" "public"."enum_inspctr_type"[] DEFAULT ARRAY[]::"public"."enum_inspctr_type"[] NOT NULL,
    "mask_insp_class" "public"."enum_insp_class"[] DEFAULT ARRAY[]::"public"."enum_insp_class"[] NOT NULL,
    "filter_org" integer[] DEFAULT ARRAY[]::integer[] NOT NULL,
    "filter_ans_prev" character varying(1028) DEFAULT NULL::character varying,
    CONSTRAINT "qstn_qid_check" CHECK (("qid" > 0))
);


--
-- Name: qstn_ans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."qstn_ans" (
    "insp_id" integer NOT NULL,
    "qid" integer NOT NULL,
    "sz_ans" character varying(8192) DEFAULT NULL::character varying,
    "n_ans" numeric(14,4) DEFAULT NULL::numeric
);


--
-- Name: qstn_ans_choice; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."qstn_ans_choice" (
    "insp_id" integer NOT NULL,
    "qid" integer NOT NULL,
    "choice_id" integer NOT NULL
);


--
-- Name: seq_qstn_choice_id; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."seq_qstn_choice_id"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: qstn_choice; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."qstn_choice" (
    "choice_id" integer DEFAULT "nextval"('"public"."seq_qstn_choice_id"'::"regclass") NOT NULL,
    "qid" integer NOT NULL,
    "sz_choice" character varying(128) NOT NULL,
    "b_show" boolean DEFAULT true NOT NULL,
    "n_ord" integer NOT NULL,
    CONSTRAINT "qstn_choice_choice_id_check" CHECK (("choice_id" > 0))
);


--
-- Name: question_choices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."question_choices" (
    "insp_id" integer NOT NULL,
    "qstn_choice" "jsonb"
);


--
-- Name: questions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."questions" (
    "org_id" integer NOT NULL,
    "qstn" "jsonb"
);


--
-- Name: schema_migrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."schema_migrations" (
    "version" bigint NOT NULL,
    "inserted_at" timestamp without time zone
);


--
-- Name: text_messages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."text_messages" (
    "id" integer NOT NULL,
    "sent_by" integer NOT NULL,
    "sent_to" character varying(25) NOT NULL,
    "message" character varying(1000),
    "status" "public"."enum_text_message_status" NOT NULL,
    "provider_response" "jsonb",
    "error_message" "text",
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL
);


--
-- Name: text_messages_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."text_messages_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: text_messages_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."text_messages_id_seq" OWNED BY "public"."text_messages"."id";


--
-- Name: user_organizations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."user_organizations" (
    "id" integer NOT NULL,
    "user_id" integer NOT NULL,
    "organization_id" integer NOT NULL,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL,
    "org_admin" boolean DEFAULT false NOT NULL,
    "org_reviewer" boolean DEFAULT false NOT NULL
);


--
-- Name: user_organizations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."user_organizations_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: user_organizations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."user_organizations_id_seq" OWNED BY "public"."user_organizations"."id";


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE "public"."users" (
    "id" integer NOT NULL,
    "name" character varying(255) NOT NULL,
    "email" character varying(255) NOT NULL,
    "password_hash" character varying(255) NOT NULL,
    "password_reset_token" character varying(255),
    "password_reset_sent_at" timestamp without time zone,
    "inserted_at" timestamp without time zone DEFAULT "now"() NOT NULL,
    "updated_at" timestamp without time zone NOT NULL,
    "phone" character varying(255) NOT NULL,
    "admin" boolean DEFAULT false NOT NULL,
    "tomb" boolean DEFAULT false NOT NULL,
    "last_login" timestamp without time zone,
    "auth_token" character varying(2000) DEFAULT ''::character varying,
    "token_expired" boolean DEFAULT false,
    "auth0_id" character varying(255) DEFAULT ''::character varying
);


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE "public"."users_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE "public"."users_id_seq" OWNED BY "public"."users"."id";


--
-- Name: vw_invoices; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW "public"."vw_invoices" AS
 SELECT "ar"."id",
    "ar"."org_id",
    "ar"."rate_id",
    "ar"."dt_created",
    "ar"."dt_due",
    "ar"."dt_paid",
    "ar"."dt_void",
    "ar"."adjustment",
    "ar"."notes",
    "ar"."dt_printed",
    COALESCE("tot"."waiv_tot", (0)::numeric) AS "waiv_tot",
    COALESCE("tot"."vtool_tot", (0)::numeric) AS "vtool_tot",
    COALESCE("tot"."discount_tot", (0)::numeric) AS "discount_tot",
    COALESCE("tot"."credit_tot", (0)::numeric) AS "credit_tot",
    COALESCE("tot"."subtotal", (0)::numeric) AS "subtotal",
    (COALESCE("tot"."subtotal", (0)::numeric) + "ar"."adjustment") AS "total",
    "org"."name" AS "org_name",
    "org"."active" AS "org_active",
    "org"."billing_email" AS "email",
    "org"."bill_phone" AS "phone",
    "org"."bill_addr" AS "addr",
    "org"."bill_city" AS "city",
    "org"."bill_state" AS "state",
    "org"."bill_zip" AS "zip",
    "br"."label" AS "rate_label",
    "br"."rate_waiv",
    "br"."rate_vtool"
   FROM ((("public"."ar_inv" "ar"
     LEFT JOIN "public"."organizations" "org" ON (("org"."id" = "ar"."org_id")))
     LEFT JOIN "public"."ar_bill_rate" "br" ON (("br"."id" = "ar"."rate_id")))
     LEFT JOIN ( SELECT "ar_inv_bind"."ar_id",
            "sum"(
                CASE
                    WHEN (("ar_inv_bind"."fee" > (0)::numeric) AND ("ar_inv_bind"."insp_id" IS NOT NULL)) THEN "ar_inv_bind"."fee"
                    ELSE NULL::numeric
                END) AS "waiv_tot",
            "sum"(
                CASE
                    WHEN (("ar_inv_bind"."fee" > (0)::numeric) AND ("ar_inv_bind"."vtool_id" IS NOT NULL)) THEN "ar_inv_bind"."fee"
                    ELSE NULL::numeric
                END) AS "vtool_tot",
            "sum"(
                CASE
                    WHEN (("ar_inv_bind"."fee" < (0)::numeric) AND ("ar_inv_bind"."insp_id" IS NOT NULL)) THEN "ar_inv_bind"."fee"
                    ELSE NULL::numeric
                END) AS "credit_tot",
            "sum"(
                CASE
                    WHEN (("ar_inv_bind"."fee" < (0)::numeric) AND ("ar_inv_bind"."insp_id" IS NULL)) THEN "ar_inv_bind"."fee"
                    ELSE NULL::numeric
                END) AS "discount_tot",
            "sum"("ar_inv_bind"."fee") AS "subtotal"
           FROM "public"."ar_inv_bind"
          GROUP BY "ar_inv_bind"."ar_id") "tot" ON (("ar"."id" = "tot"."ar_id")));


--
-- Name: vw_uninvoiced; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW "public"."vw_uninvoiced" AS
 SELECT 'insp'::"text" AS "type",
    "ln"."organization_id" AS "org_id",
    "org"."name",
    "itm"."id" AS "insp_id",
    NULL::integer AS "attest_id",
    NULL::integer AS "vtool_id",
    "itm"."inserted_at" AS "dt_created",
    "ln"."address",
    "ln"."file_id" AS "loan_file",
    "itm"."inspector_type",
    "itm"."status" AS "insp_status",
    NULL::"public"."enum_attest_status" AS "attest_status",
    "br"."rate_waiv" AS "fee",
    NULL::character(1) AS "report_type",
    "ln"."type" AS "loan_type",
    NULL::"public"."enum_attest_type" AS "attestation_type",
    NULL::character(1) AS "product_type",
    NULL::character(1) AS "previous_product_type",
    "itm"."created_by" AS "requester_id",
    "itm"."completed_at"
   FROM ((("public"."inspections" "itm"
     LEFT JOIN "public"."loans" "ln" ON ((("itm"."loan_id" = "ln"."id") AND ("ln"."is_billed" = false))))
     LEFT JOIN "public"."organizations" "org" ON (("ln"."organization_id" = "org"."id")))
     LEFT JOIN "public"."ar_bill_rate" "br" ON (("org"."bill_rate" = "br"."id")))
  WHERE (("itm"."inv_id" IS NULL) AND ("itm"."attestation_id" IS NULL) AND ("itm"."tomb" = false) AND ("ln"."tomb" = false))
UNION ALL
 SELECT 'attest'::"text" AS "type",
    "ln"."organization_id" AS "org_id",
    "org"."name",
    "itm"."id" AS "insp_id",
    "att"."id" AS "attest_id",
    NULL::integer AS "vtool_id",
    "att"."inserted_at" AS "dt_created",
    "ln"."address",
    "ln"."file_id" AS "loan_file",
    "itm"."inspector_type",
    NULL::"public"."enum_insp_status" AS "insp_status",
    "att"."status" AS "attest_status",
    "br"."rate_waiv" AS "fee",
    NULL::character(1) AS "report_type",
    "ln"."type" AS "loan_type",
    "att"."type" AS "attestation_type",
    NULL::character(1) AS "product_type",
    NULL::character(1) AS "previous_product_type",
    "itm"."created_by" AS "requester_id",
    "itm"."completed_at"
   FROM (((("public"."attestations" "att"
     LEFT JOIN "public"."inspections" "itm" ON (("att"."id" = "itm"."attestation_id")))
     LEFT JOIN "public"."loans" "ln" ON ((("itm"."loan_id" = "ln"."id") AND ("ln"."is_billed" = false))))
     LEFT JOIN "public"."organizations" "org" ON (("ln"."organization_id" = "org"."id")))
     LEFT JOIN "public"."ar_bill_rate" "br" ON (("org"."bill_rate" = "br"."id")))
  WHERE (("itm"."inv_id" IS NULL) AND ("itm"."tomb" = false) AND ("ln"."tomb" = false))
UNION ALL
 SELECT 'eval'::"text" AS "type",
    "itm"."org_id",
    "org"."name",
    NULL::integer AS "insp_id",
    NULL::integer AS "attest_id",
    "itm"."id" AS "vtool_id",
    "itm"."dt_created",
    "itm"."address",
    NULL::character varying AS "loan_file",
    NULL::"public"."enum_inspctr_type" AS "inspector_type",
    NULL::"public"."enum_insp_status" AS "insp_status",
    NULL::"public"."enum_attest_status" AS "attest_status",
    "br"."rate_vtool" AS "fee",
    "itm"."report_type",
    NULL::"public"."enum_loan_type" AS "loan_type",
    NULL::"public"."enum_attest_type" AS "attestation_type",
    "itm"."product_type",
    "itm"."previous_product_type",
    "itm"."requester_id",
    "itm"."dt_created" AS "completed_at"
   FROM (("public"."ar_itm_vtool" "itm"
     LEFT JOIN "public"."organizations" "org" ON (("itm"."org_id" = "org"."id")))
     LEFT JOIN "public"."ar_bill_rate" "br" ON (("org"."bill_rate" = "br"."id")))
  WHERE ("itm"."inv_id" IS NULL);


--
-- Name: API_Execution_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."API_Execution_log" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."API_Execution_log_id_seq"'::"regclass");


--
-- Name: ar_bill_rate id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_bill_rate" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."ar_bill_rate_id_seq"'::"regclass");


--
-- Name: ar_inv id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_inv" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."ar_inv_id_seq"'::"regclass");


--
-- Name: ar_itm_vtool id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_itm_vtool" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."ar_itm_vtool_id_seq"'::"regclass");


--
-- Name: attestation_documents id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."attestation_documents" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."attestation_documents_id_seq"'::"regclass");


--
-- Name: attestation_templates id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."attestation_templates" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."attestation_templates_id_seq"'::"regclass");


--
-- Name: attestations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."attestations" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."attestations_id_seq"'::"regclass");


--
-- Name: entries id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."entries" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."entries_id_seq"'::"regclass");


--
-- Name: event_status_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."event_status_log" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."inspection_event_status_log_id_seq"'::"regclass");


--
-- Name: events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."events" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."events_id_seq"'::"regclass");


--
-- Name: goose_db_version id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."goose_db_version" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."goose_db_version_id_seq"'::"regclass");


--
-- Name: image_comments id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."image_comments" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."image_comments_id_seq"'::"regclass");


--
-- Name: images id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."images" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."images_id_seq"'::"regclass");


--
-- Name: inspections id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."inspections_id_seq"'::"regclass");


--
-- Name: job_scheduler id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."job_scheduler_id_seq"'::"regclass");


--
-- Name: job_scheduler_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler_logs" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."job_scheduler_logs_id_seq"'::"regclass");


--
-- Name: lenders id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."lenders" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."lenders_id_seq"'::"regclass");


--
-- Name: loan_line_items id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."loan_line_items" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."loan_line_items_id_seq"'::"regclass");


--
-- Name: loans id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."loans" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."loans_id_seq"'::"regclass");


--
-- Name: notification_execution_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notification_execution_log" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."notification_execution_log_id_seq"'::"regclass");


--
-- Name: notification_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notification_logs" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."notification_logs_id_seq"'::"regclass");


--
-- Name: notifications id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notifications" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."notifications_id_seq"'::"regclass");


--
-- Name: organization_inspectors id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_inspectors" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."organization_inspectors_id_seq"'::"regclass");


--
-- Name: organization_line_items id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_line_items" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."organization_line_items_id_seq"'::"regclass");


--
-- Name: organizations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organizations" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."organizations_id_seq"'::"regclass");


--
-- Name: text_messages id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."text_messages" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."text_messages_id_seq"'::"regclass");


--
-- Name: user_organizations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."user_organizations" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."user_organizations_id_seq"'::"regclass");


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."users" ALTER COLUMN "id" SET DEFAULT "nextval"('"public"."users_id_seq"'::"regclass");


--
-- Name: API_Execution_log API_Execution_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."API_Execution_log"
    ADD CONSTRAINT "API_Execution_log_pkey" PRIMARY KEY ("id");


--
-- Name: allocation_template_line_items allocation_template_line_item_allocation_template_id_alloca_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."allocation_template_line_items"
    ADD CONSTRAINT "allocation_template_line_item_allocation_template_id_alloca_key" UNIQUE ("allocation_template_id", "allocation_name");


--
-- Name: allocation_template_line_items allocation_template_line_item_allocation_template_id_sort_o_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."allocation_template_line_items"
    ADD CONSTRAINT "allocation_template_line_item_allocation_template_id_sort_o_key" UNIQUE ("allocation_template_id", "sort_order");


--
-- Name: allocation_template_line_items allocation_template_line_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."allocation_template_line_items"
    ADD CONSTRAINT "allocation_template_line_items_pkey" PRIMARY KEY ("id");


--
-- Name: allocation_template allocation_template_organization_id_template_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."allocation_template"
    ADD CONSTRAINT "allocation_template_organization_id_template_name_key" UNIQUE ("organization_id", "template_name");


--
-- Name: allocation_template allocation_template_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."allocation_template"
    ADD CONSTRAINT "allocation_template_pkey" PRIMARY KEY ("id");


--
-- Name: ar_bill_rate ar_bill_rate_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_bill_rate"
    ADD CONSTRAINT "ar_bill_rate_pkey" PRIMARY KEY ("id");


--
-- Name: ar_inv ar_inv_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_inv"
    ADD CONSTRAINT "ar_inv_pkey" PRIMARY KEY ("id");


--
-- Name: ar_itm_vtool ar_itm_vtool_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_itm_vtool"
    ADD CONSTRAINT "ar_itm_vtool_pkey" PRIMARY KEY ("id");


--
-- Name: ar_itm_vtool ar_itm_vtool_query_id_product_type_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_itm_vtool"
    ADD CONSTRAINT "ar_itm_vtool_query_id_product_type_key" UNIQUE ("query_id", "product_type");


--
-- Name: attestation_templates attestation_templates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."attestation_templates"
    ADD CONSTRAINT "attestation_templates_pkey" PRIMARY KEY ("id");


--
-- Name: attestations attestations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."attestations"
    ADD CONSTRAINT "attestations_pkey" PRIMARY KEY ("id");


--
-- Name: entries entries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."entries"
    ADD CONSTRAINT "entries_pkey" PRIMARY KEY ("id");


--
-- Name: events events_event_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."events"
    ADD CONSTRAINT "events_event_name_key" UNIQUE ("event_name");


--
-- Name: events events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."events"
    ADD CONSTRAINT "events_pkey" PRIMARY KEY ("id");


--
-- Name: goose_db_version goose_db_version_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."goose_db_version"
    ADD CONSTRAINT "goose_db_version_pkey" PRIMARY KEY ("id");


--
-- Name: image_comments image_comments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."image_comments"
    ADD CONSTRAINT "image_comments_pkey" PRIMARY KEY ("id");


--
-- Name: images images_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."images"
    ADD CONSTRAINT "images_pkey" PRIMARY KEY ("id");


--
-- Name: insp_hist insp_hist_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."insp_hist"
    ADD CONSTRAINT "insp_hist_pkey" PRIMARY KEY ("id");


--
-- Name: event_status_log inspection_event_status_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."event_status_log"
    ADD CONSTRAINT "inspection_event_status_log_pkey" PRIMARY KEY ("id");


--
-- Name: inspection_foxy_ai_details inspection_foxy_ai_details_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspection_foxy_ai_details"
    ADD CONSTRAINT "inspection_foxy_ai_details_pkey" PRIMARY KEY ("inspection_id");


--
-- Name: inspections inspections_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections"
    ADD CONSTRAINT "inspections_pkey" PRIMARY KEY ("id");


--
-- Name: job_scheduler_logs job_scheduler_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler_logs"
    ADD CONSTRAINT "job_scheduler_logs_pkey" PRIMARY KEY ("id");


--
-- Name: job_scheduler job_scheduler_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler"
    ADD CONSTRAINT "job_scheduler_pkey" PRIMARY KEY ("id");


--
-- Name: lenders lenders_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."lenders"
    ADD CONSTRAINT "lenders_pkey" PRIMARY KEY ("id");


--
-- Name: loan_line_items loan_line_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."loan_line_items"
    ADD CONSTRAINT "loan_line_items_pkey" PRIMARY KEY ("id");


--
-- Name: loans loans_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."loans"
    ADD CONSTRAINT "loans_pkey" PRIMARY KEY ("id");


--
-- Name: notification_execution_log notification_execution_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notification_execution_log"
    ADD CONSTRAINT "notification_execution_log_pkey" PRIMARY KEY ("id");


--
-- Name: notification_logs notification_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notification_logs"
    ADD CONSTRAINT "notification_logs_pkey" PRIMARY KEY ("id");


--
-- Name: notifications notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notifications"
    ADD CONSTRAINT "notifications_pkey" PRIMARY KEY ("id");


--
-- Name: org_config org_config_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."org_config"
    ADD CONSTRAINT "org_config_pkey" PRIMARY KEY ("org_id");


--
-- Name: organization_inspectors organization_inspectors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_inspectors"
    ADD CONSTRAINT "organization_inspectors_pkey" PRIMARY KEY ("id");


--
-- Name: organization_line_items organization_line_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_line_items"
    ADD CONSTRAINT "organization_line_items_pkey" PRIMARY KEY ("id");


--
-- Name: organization_timeouts organization_timeouts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_timeouts"
    ADD CONSTRAINT "organization_timeouts_pkey" PRIMARY KEY ("organization_id", "inspector_type");


--
-- Name: organizations organizations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organizations"
    ADD CONSTRAINT "organizations_pkey" PRIMARY KEY ("id");


--
-- Name: qstn_ans pk_qstn_ans; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_ans"
    ADD CONSTRAINT "pk_qstn_ans" PRIMARY KEY ("insp_id", "qid");


--
-- Name: qstn_ans_choice pk_qstn_ans_choice; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_ans_choice"
    ADD CONSTRAINT "pk_qstn_ans_choice" PRIMARY KEY ("insp_id", "qid", "choice_id");


--
-- Name: qstn_choice qstn_choice_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_choice"
    ADD CONSTRAINT "qstn_choice_pkey" PRIMARY KEY ("choice_id");


--
-- Name: qstn qstn_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn"
    ADD CONSTRAINT "qstn_pkey" PRIMARY KEY ("qid");


--
-- Name: question_choices question_choices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."question_choices"
    ADD CONSTRAINT "question_choices_pkey" PRIMARY KEY ("insp_id");


--
-- Name: questions questions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."questions"
    ADD CONSTRAINT "questions_pkey" PRIMARY KEY ("org_id");


--
-- Name: schema_migrations schema_migrations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."schema_migrations"
    ADD CONSTRAINT "schema_migrations_pkey" PRIMARY KEY ("version");


--
-- Name: text_messages text_messages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."text_messages"
    ADD CONSTRAINT "text_messages_pkey" PRIMARY KEY ("id");


--
-- Name: user_organizations user_organizations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."user_organizations"
    ADD CONSTRAINT "user_organizations_pkey" PRIMARY KEY ("id");


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."users"
    ADD CONSTRAINT "users_pkey" PRIMARY KEY ("id");


--
-- Name: ar_bill_rate_label_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ar_bill_rate_label_idx" ON "public"."ar_bill_rate" USING "btree" ("label");


--
-- Name: ar_inv_dt_created_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ar_inv_dt_created_idx" ON "public"."ar_inv" USING "btree" ("dt_created");


--
-- Name: ar_inv_dt_due_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ar_inv_dt_due_idx" ON "public"."ar_inv" USING "btree" ("dt_due");


--
-- Name: ar_inv_dt_paid_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ar_inv_dt_paid_idx" ON "public"."ar_inv" USING "btree" ("dt_paid");


--
-- Name: ar_inv_dt_void_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ar_inv_dt_void_idx" ON "public"."ar_inv" USING "btree" ("dt_void");


--
-- Name: ar_inv_printed; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ar_inv_printed" ON "public"."ar_inv" USING "btree" ("dt_printed");


--
-- Name: ar_itm_vtool_dt_created_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ar_itm_vtool_dt_created_idx" ON "public"."ar_itm_vtool" USING "btree" ("dt_created");


--
-- Name: entries_inspection_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "entries_inspection_id_index" ON "public"."entries" USING "btree" ("inspection_id");


--
-- Name: entries_inspection_id_loan_line_item_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX "entries_inspection_id_loan_line_item_id_index" ON "public"."entries" USING "btree" ("inspection_id", "loan_line_item_id");


--
-- Name: idx_text_messages_sent_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "idx_text_messages_sent_by" ON "public"."text_messages" USING "btree" ("sent_by");


--
-- Name: image_comments_assoc_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "image_comments_assoc_id_index" ON "public"."image_comments" USING "btree" ("assoc_id");


--
-- Name: images_inspection_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "images_inspection_id_index" ON "public"."images" USING "btree" ("inspection_id");


--
-- Name: insp_hist_action_at_ix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "insp_hist_action_at_ix" ON "public"."insp_hist" USING "btree" ("action_at");


--
-- Name: inspections_do_notify_ix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "inspections_do_notify_ix" ON "public"."inspections" USING "btree" ("do_notify");


--
-- Name: inspections_organization_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "inspections_organization_id_index" ON "public"."inspections" USING "btree" ("organization_id");


--
-- Name: ix_insp_cls; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ix_insp_cls" ON "public"."inspections" USING "btree" ("insp_cls");


--
-- Name: ix_insp_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ix_insp_status" ON "public"."inspections" USING "btree" ("status");


--
-- Name: ix_inspctr_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ix_inspctr_type" ON "public"."inspections" USING "btree" ("inspector_type");


--
-- Name: ix_qstn_choice_ord; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ix_qstn_choice_ord" ON "public"."qstn_choice" USING "btree" ("qid", "n_ord");


--
-- Name: ix_qstn_ord; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "ix_qstn_ord" ON "public"."qstn" USING "btree" ("n_ord");


--
-- Name: lenders_name_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "lenders_name_index" ON "public"."lenders" USING "btree" ("name");


--
-- Name: lenders_state_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "lenders_state_index" ON "public"."lenders" USING "btree" ("state");


--
-- Name: loan_line_items_assoc_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "loan_line_items_assoc_id_index" ON "public"."loan_line_items" USING "btree" ("assoc_id");


--
-- Name: loan_line_items_assoc_id_name_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX "loan_line_items_assoc_id_name_index" ON "public"."loan_line_items" USING "btree" ("assoc_id", "name");


--
-- Name: loans_organization_id_file_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX "loans_organization_id_file_id_index" ON "public"."loans" USING "btree" ("organization_id", "file_id");


--
-- Name: loans_organization_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "loans_organization_id_index" ON "public"."loans" USING "btree" ("organization_id");


--
-- Name: organization_inspectors_organization_id_user_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX "organization_inspectors_organization_id_user_id_index" ON "public"."organization_inspectors" USING "btree" ("organization_id", "user_id");


--
-- Name: organization_line_items_assoc_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "organization_line_items_assoc_id_index" ON "public"."organization_line_items" USING "btree" ("assoc_id");


--
-- Name: organization_line_items_assoc_id_name_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX "organization_line_items_assoc_id_name_index" ON "public"."organization_line_items" USING "btree" ("assoc_id", "name");


--
-- Name: user_organizations_organization_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "user_organizations_organization_id_index" ON "public"."user_organizations" USING "btree" ("organization_id");


--
-- Name: user_organizations_user_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "user_organizations_user_id_index" ON "public"."user_organizations" USING "btree" ("user_id");


--
-- Name: user_organizations_user_id_organization_id_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX "user_organizations_user_id_organization_id_index" ON "public"."user_organizations" USING "btree" ("user_id", "organization_id");


--
-- Name: users_email_index; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX "users_email_index" ON "public"."users" USING "btree" ("email");


--
-- Name: users_last_login_ix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "users_last_login_ix" ON "public"."users" USING "btree" ("last_login");


--
-- Name: users_name_ix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "users_name_ix" ON "public"."users" USING "btree" ("name");


--
-- Name: users_tomb_ix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX "users_tomb_ix" ON "public"."users" USING "btree" ("tomb");


--
-- Name: allocation_template_line_items allocation_template_line_items_template_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."allocation_template_line_items"
    ADD CONSTRAINT "allocation_template_line_items_template_id_fkey" FOREIGN KEY ("allocation_template_id") REFERENCES "public"."allocation_template"("id") ON DELETE CASCADE;


--
-- Name: allocation_template allocation_template_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."allocation_template"
    ADD CONSTRAINT "allocation_template_organization_id_fkey" FOREIGN KEY ("organization_id") REFERENCES "public"."organizations"("id") ON DELETE CASCADE;


--
-- Name: ar_inv_bind ar_inv_bind_ar_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_inv_bind"
    ADD CONSTRAINT "ar_inv_bind_ar_id_fkey" FOREIGN KEY ("ar_id") REFERENCES "public"."ar_inv"("id") ON DELETE CASCADE;


--
-- Name: ar_inv_bind ar_inv_bind_attest_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_inv_bind"
    ADD CONSTRAINT "ar_inv_bind_attest_id_fkey" FOREIGN KEY ("attest_id") REFERENCES "public"."attestations"("id");


--
-- Name: ar_inv_bind ar_inv_bind_insp_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_inv_bind"
    ADD CONSTRAINT "ar_inv_bind_insp_id_fkey" FOREIGN KEY ("insp_id") REFERENCES "public"."inspections"("id");


--
-- Name: ar_inv_bind ar_inv_bind_vtool_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_inv_bind"
    ADD CONSTRAINT "ar_inv_bind_vtool_id_fkey" FOREIGN KEY ("vtool_id") REFERENCES "public"."ar_itm_vtool"("id");


--
-- Name: ar_inv ar_inv_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_inv"
    ADD CONSTRAINT "ar_inv_org_id_fkey" FOREIGN KEY ("org_id") REFERENCES "public"."organizations"("id");


--
-- Name: ar_inv ar_inv_rate_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_inv"
    ADD CONSTRAINT "ar_inv_rate_id_fkey" FOREIGN KEY ("rate_id") REFERENCES "public"."ar_bill_rate"("id");


--
-- Name: ar_itm_vtool ar_itm_vtool_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_itm_vtool"
    ADD CONSTRAINT "ar_itm_vtool_org_id_fkey" FOREIGN KEY ("org_id") REFERENCES "public"."organizations"("id");


--
-- Name: attestation_documents attestation_documents_attestation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."attestation_documents"
    ADD CONSTRAINT "attestation_documents_attestation_id_fkey" FOREIGN KEY ("attestation_id") REFERENCES "public"."attestations"("id") ON DELETE CASCADE;


--
-- Name: attestation_documents attestation_documents_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."attestation_documents"
    ADD CONSTRAINT "attestation_documents_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE CASCADE;


--
-- Name: entries entries_inspection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."entries"
    ADD CONSTRAINT "entries_inspection_id_fkey" FOREIGN KEY ("inspection_id") REFERENCES "public"."inspections"("id") ON DELETE CASCADE;


--
-- Name: entries entries_loan_line_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."entries"
    ADD CONSTRAINT "entries_loan_line_item_id_fkey" FOREIGN KEY ("loan_line_item_id") REFERENCES "public"."loan_line_items"("id") ON DELETE CASCADE;


--
-- Name: attestations fk_attestations_attester_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."attestations"
    ADD CONSTRAINT "fk_attestations_attester_id" FOREIGN KEY ("attester_id") REFERENCES "public"."users"("id");


--
-- Name: job_scheduler fk_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler"
    ADD CONSTRAINT "fk_created_by" FOREIGN KEY ("created_by") REFERENCES "public"."users"("id") ON DELETE SET NULL;


--
-- Name: job_scheduler fk_event_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler"
    ADD CONSTRAINT "fk_event_id" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE CASCADE;


--
-- Name: inspections fk_inspections_ar_inv; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections"
    ADD CONSTRAINT "fk_inspections_ar_inv" FOREIGN KEY ("inv_id") REFERENCES "public"."ar_inv"("id");


--
-- Name: inspections fk_inspections_attestation_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections"
    ADD CONSTRAINT "fk_inspections_attestation_id" FOREIGN KEY ("attestation_id") REFERENCES "public"."attestations"("id");


--
-- Name: ar_itm_vtool fk_itm_vtool_ar_inv; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_itm_vtool"
    ADD CONSTRAINT "fk_itm_vtool_ar_inv" FOREIGN KEY ("inv_id") REFERENCES "public"."ar_inv"("id");


--
-- Name: ar_itm_vtool fk_itm_vtool_requester_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."ar_itm_vtool"
    ADD CONSTRAINT "fk_itm_vtool_requester_id" FOREIGN KEY ("requester_id") REFERENCES "public"."users"("id");


--
-- Name: job_scheduler_logs fk_job_scheduler_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler_logs"
    ADD CONSTRAINT "fk_job_scheduler_id" FOREIGN KEY ("job_scheduler_id") REFERENCES "public"."job_scheduler"("id") ON DELETE CASCADE;


--
-- Name: organizations fk_org_bill_rate; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organizations"
    ADD CONSTRAINT "fk_org_bill_rate" FOREIGN KEY ("bill_rate") REFERENCES "public"."ar_bill_rate"("id");


--
-- Name: job_scheduler fk_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler"
    ADD CONSTRAINT "fk_updated_by" FOREIGN KEY ("updated_by") REFERENCES "public"."users"("id") ON DELETE SET NULL;


--
-- Name: image_comments image_comments_assoc_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."image_comments"
    ADD CONSTRAINT "image_comments_assoc_id_fkey" FOREIGN KEY ("assoc_id") REFERENCES "public"."images"("id") ON DELETE CASCADE;


--
-- Name: image_comments image_comments_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."image_comments"
    ADD CONSTRAINT "image_comments_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE CASCADE;


--
-- Name: images images_inspection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."images"
    ADD CONSTRAINT "images_inspection_id_fkey" FOREIGN KEY ("inspection_id") REFERENCES "public"."inspections"("id") ON DELETE CASCADE;


--
-- Name: images images_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."images"
    ADD CONSTRAINT "images_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE CASCADE;


--
-- Name: insp_hist insp_hist_insp_fk; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."insp_hist"
    ADD CONSTRAINT "insp_hist_insp_fk" FOREIGN KEY ("insp_id") REFERENCES "public"."inspections"("id") ON DELETE CASCADE;


--
-- Name: inspection_foxy_ai_details inspection_foxy_ai_details_inspection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspection_foxy_ai_details"
    ADD CONSTRAINT "inspection_foxy_ai_details_inspection_id_fkey" FOREIGN KEY ("inspection_id") REFERENCES "public"."inspections"("id");


--
-- Name: inspections inspections_completed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections"
    ADD CONSTRAINT "inspections_completed_by_fkey" FOREIGN KEY ("completed_by") REFERENCES "public"."users"("id");


--
-- Name: inspections inspections_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections"
    ADD CONSTRAINT "inspections_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "public"."users"("id");


--
-- Name: inspections inspections_inspector_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections"
    ADD CONSTRAINT "inspections_inspector_id_fkey" FOREIGN KEY ("inspector_id") REFERENCES "public"."users"("id");


--
-- Name: inspections inspections_loan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections"
    ADD CONSTRAINT "inspections_loan_id_fkey" FOREIGN KEY ("loan_id") REFERENCES "public"."loans"("id");


--
-- Name: inspections inspections_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."inspections"
    ADD CONSTRAINT "inspections_organization_id_fkey" FOREIGN KEY ("organization_id") REFERENCES "public"."organizations"("id");


--
-- Name: job_scheduler_logs job_scheduler_logs_job_scheduler_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."job_scheduler_logs"
    ADD CONSTRAINT "job_scheduler_logs_job_scheduler_id_fkey" FOREIGN KEY ("job_scheduler_id") REFERENCES "public"."job_scheduler"("id") ON DELETE CASCADE;


--
-- Name: loan_line_items loan_line_items_assoc_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."loan_line_items"
    ADD CONSTRAINT "loan_line_items_assoc_id_fkey" FOREIGN KEY ("assoc_id") REFERENCES "public"."loans"("id") ON DELETE CASCADE;


--
-- Name: loans loans_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."loans"
    ADD CONSTRAINT "loans_created_by_fkey" FOREIGN KEY ("created_by") REFERENCES "public"."users"("id");


--
-- Name: loans loans_lender_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."loans"
    ADD CONSTRAINT "loans_lender_id_fkey" FOREIGN KEY ("lender_id") REFERENCES "public"."lenders"("id");


--
-- Name: loans loans_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."loans"
    ADD CONSTRAINT "loans_organization_id_fkey" FOREIGN KEY ("organization_id") REFERENCES "public"."organizations"("id");


--
-- Name: notification_execution_log notification_execution_log_notification_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notification_execution_log"
    ADD CONSTRAINT "notification_execution_log_notification_id_fkey" FOREIGN KEY ("notification_id") REFERENCES "public"."notifications"("id") ON DELETE CASCADE;


--
-- Name: notification_logs notification_logs_notification_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notification_logs"
    ADD CONSTRAINT "notification_logs_notification_id_fkey" FOREIGN KEY ("notification_id") REFERENCES "public"."notifications"("id") ON DELETE CASCADE;


--
-- Name: notifications notifications_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."notifications"
    ADD CONSTRAINT "notifications_event_id_fkey" FOREIGN KEY ("event_id") REFERENCES "public"."events"("id") ON DELETE CASCADE;


--
-- Name: org_config org_config_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."org_config"
    ADD CONSTRAINT "org_config_org_id_fkey" FOREIGN KEY ("org_id") REFERENCES "public"."organizations"("id");


--
-- Name: organization_timeouts org_tmout_org; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_timeouts"
    ADD CONSTRAINT "org_tmout_org" FOREIGN KEY ("organization_id") REFERENCES "public"."organizations"("id") ON DELETE CASCADE;


--
-- Name: organization_timeouts org_tmout_user; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_timeouts"
    ADD CONSTRAINT "org_tmout_user" FOREIGN KEY ("fallback_user") REFERENCES "public"."users"("id") ON DELETE CASCADE;


--
-- Name: organization_inspectors organization_inspectors_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_inspectors"
    ADD CONSTRAINT "organization_inspectors_organization_id_fkey" FOREIGN KEY ("organization_id") REFERENCES "public"."organizations"("id") ON DELETE CASCADE;


--
-- Name: organization_inspectors organization_inspectors_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_inspectors"
    ADD CONSTRAINT "organization_inspectors_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE CASCADE;


--
-- Name: organization_line_items organization_line_items_assoc_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."organization_line_items"
    ADD CONSTRAINT "organization_line_items_assoc_id_fkey" FOREIGN KEY ("assoc_id") REFERENCES "public"."organizations"("id") ON DELETE CASCADE;


--
-- Name: qstn_ans_choice qstn_ans_choice_choice_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_ans_choice"
    ADD CONSTRAINT "qstn_ans_choice_choice_id_fkey" FOREIGN KEY ("choice_id") REFERENCES "public"."qstn_choice"("choice_id") ON DELETE CASCADE;


--
-- Name: qstn_ans_choice qstn_ans_choice_insp_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_ans_choice"
    ADD CONSTRAINT "qstn_ans_choice_insp_id_fkey" FOREIGN KEY ("insp_id") REFERENCES "public"."inspections"("id") ON DELETE CASCADE;


--
-- Name: qstn_ans_choice qstn_ans_choice_qid_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_ans_choice"
    ADD CONSTRAINT "qstn_ans_choice_qid_fkey" FOREIGN KEY ("qid") REFERENCES "public"."qstn"("qid") ON DELETE CASCADE;


--
-- Name: qstn_ans qstn_ans_insp_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_ans"
    ADD CONSTRAINT "qstn_ans_insp_id_fkey" FOREIGN KEY ("insp_id") REFERENCES "public"."inspections"("id") ON DELETE CASCADE;


--
-- Name: qstn_ans qstn_ans_qid_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_ans"
    ADD CONSTRAINT "qstn_ans_qid_fkey" FOREIGN KEY ("qid") REFERENCES "public"."qstn"("qid") ON DELETE CASCADE;


--
-- Name: qstn_choice qstn_choice_qid_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."qstn_choice"
    ADD CONSTRAINT "qstn_choice_qid_fkey" FOREIGN KEY ("qid") REFERENCES "public"."qstn"("qid") ON DELETE CASCADE;


--
-- Name: question_choices question_choices_insp_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."question_choices"
    ADD CONSTRAINT "question_choices_insp_id_fkey" FOREIGN KEY ("insp_id") REFERENCES "public"."inspections"("id");


--
-- Name: questions questions_org_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."questions"
    ADD CONSTRAINT "questions_org_id_fkey" FOREIGN KEY ("org_id") REFERENCES "public"."organizations"("id");


--
-- Name: text_messages text_messages_sent_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."text_messages"
    ADD CONSTRAINT "text_messages_sent_by_fkey" FOREIGN KEY ("sent_by") REFERENCES "public"."users"("id") ON DELETE CASCADE;


--
-- Name: user_organizations user_organizations_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."user_organizations"
    ADD CONSTRAINT "user_organizations_organization_id_fkey" FOREIGN KEY ("organization_id") REFERENCES "public"."organizations"("id");


--
-- Name: user_organizations user_organizations_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY "public"."user_organizations"
    ADD CONSTRAINT "user_organizations_user_id_fkey" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--
