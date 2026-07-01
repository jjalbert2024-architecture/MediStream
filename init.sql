-- MediStream — Medallion schema (Bronze / Silver / Gold)
-- Auto-run by the postgres container on first startup via docker-entrypoint-initdb.d

CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

-- ══════════════════════════════════════════════════════════════
-- BRONZE — immutable raw HL7 audit log
-- ══════════════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS bronze.hl7_raw (
    raw_id               SERIAL PRIMARY KEY,
    message_type         VARCHAR(50),
    raw_message_content  TEXT NOT NULL,
    data_provenance      JSONB,
    ingested_at          TIMESTAMP NOT NULL DEFAULT NOW()
);

-- ══════════════════════════════════════════════════════════════
-- SILVER — parsed, validated FHIR-structured clinical data
-- ══════════════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS silver.patients (
    patient_id     VARCHAR(50) PRIMARY KEY,
    patient_name   VARCHAR(200),
    gender         VARCHAR(10),
    updated_at     TIMESTAMP NOT NULL DEFAULT NOW(),
    data_provenance JSONB
);

CREATE TABLE IF NOT EXISTS silver.encounters (
    encounter_id         VARCHAR(50) PRIMARY KEY,
    patient_id           VARCHAR(50) NOT NULL REFERENCES silver.patients(patient_id),
    admit_ts              TIMESTAMP,
    department            VARCHAR(50),
    attending_physician   VARCHAR(200),
    status                VARCHAR(20) DEFAULT 'active',
    data_provenance       JSONB
);

CREATE TABLE IF NOT EXISTS silver.diagnoses (
    id                     SERIAL PRIMARY KEY,
    encounter_id           VARCHAR(50) NOT NULL REFERENCES silver.encounters(encounter_id),
    patient_id             VARCHAR(50) NOT NULL REFERENCES silver.patients(patient_id),
    diagnosis_code         VARCHAR(20),
    diagnosis_description  VARCHAR(200),
    data_provenance        JSONB
);

CREATE TABLE IF NOT EXISTS silver.observations (
    id                  SERIAL PRIMARY KEY,
    encounter_id        VARCHAR(50) NOT NULL REFERENCES silver.encounters(encounter_id),
    patient_id          VARCHAR(50) NOT NULL REFERENCES silver.patients(patient_id),
    observation_type    VARCHAR(50),
    observation_value   NUMERIC,
    observation_unit    VARCHAR(20),
    status               VARCHAR(20) DEFAULT 'final',
    recorded_at          TIMESTAMP,
    data_provenance      JSONB
);

CREATE TABLE IF NOT EXISTS silver.quality_logs (
    id               SERIAL PRIMARY KEY,
    table_name       VARCHAR(50),
    record_id        VARCHAR(100),
    rule_violated    TEXT,
    log_severity     VARCHAR(20),
    data_provenance  JSONB,
    logged_at        TIMESTAMP NOT NULL DEFAULT NOW()
);

-- ══════════════════════════════════════════════════════════════
-- GOLD — curated view consumed by the dashboard API
-- ══════════════════════════════════════════════════════════════

CREATE OR REPLACE VIEW gold.clinical_command_center AS
SELECT
    e.encounter_id,
    e.admit_ts                         AS admission_time,
    p.patient_name,
    p.gender,
    e.department,
    e.attending_physician              AS doctor,
    d.diagnosis_description            AS primary_diagnosis,
    MAX(CASE WHEN o.observation_type = 'Heart Rate'  THEN o.observation_value END) AS heart_rate,
    MAX(CASE WHEN o.observation_type = 'Systolic BP' THEN o.observation_value END) AS sys_bp
FROM silver.encounters e
JOIN silver.patients     p ON p.patient_id   = e.patient_id
JOIN silver.diagnoses    d ON d.encounter_id = e.encounter_id
JOIN silver.observations o ON o.encounter_id = e.encounter_id
GROUP BY
    e.encounter_id, e.admit_ts, p.patient_name, p.gender,
    e.department, e.attending_physician, d.diagnosis_description;
