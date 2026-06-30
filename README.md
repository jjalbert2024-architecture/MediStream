# MediStream — Real-Time Clinical Data Pipeline

MediStream is a real-time healthcare data pipeline that transforms legacy **HL7 v2** messages into **FHIR R4** standards, surfacing clinical intelligence through a live Streamlit dashboard built for medical staff.

---

## What is this project trying to achieve?

Hospitals generate enormous amounts of clinical data every second — patient admissions, vital sign readings, diagnoses, lab results. Historically this data lives in isolated, legacy systems that speak old formats (HL7 v2) and cannot easily talk to modern tools.

**MediStream solves this by building a real-time data pipeline that:**

1. Ingests raw legacy HL7 v2 messages from a simulated hospital system
2. Preserves every original message for audit (regulatory compliance)
3. Transforms the raw data into the modern FHIR R4 standard
4. Runs automated quality checks to catch clinical data errors
5. Surfaces clean, curated data to a live dashboard that medical staff can act on

**Who benefits?**

- **Charge nurses and ward managers** — see live bed occupancy across all departments (ICU, ER, Surgery, Radiology) so they can make staffing decisions
- **Attending physicians** — spot critical patients (high heart rate, Sepsis diagnosis) at a glance with triage colour coding
- **Clinical informaticists** — monitor data quality scores and flag records with anomalies (e.g. male patient flagged as pregnant, heart rate outside safe range)
- **Compliance teams** — every original HL7 message is stored verbatim in the Bronze layer for audit trails

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          DATA GENERATOR                                     │
│   Python Simulator                                                          │
│   The Mock Hospital. Generates HL7 v2 messages in memory and publishes     │
│   them directly to Kafka using kafka-python. No files are written.         │
└────────────────────────────┬────────────────────────────────────────────────┘
                             │  HL7 v2 string (one message per patient)
                             │  published via KafkaProducer → localhost:9093
                             ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          APACHE KAFKA                                       │
│   The Splitter. Holds the message on topic `hospital-events-raw` so        │
│   multiple consumers can read it independently.                             │
└──────────────────┬─────────────────────────────────────┬───────────────────┘
                   │                                     │
        ┌──────────▼──────────┐              ┌───────────▼──────────┐
        │  THE ARCHIVER       │              │  THE REFINER         │
        │  Java (Raw HL7)     │              │  Java (HAPI FHIR)    │
        │                     │              │                      │
        │  Listens to Kafka.  │              │  Listens to Kafka    │
        │  Inserts the exact  │              │  (same topic).       │
        │  raw HL7 string     │              │  Parses HL7 → FHIR   │
        │  into PostgreSQL    │              │  JSON. Validates     │
        │  for audit.         │              │  structure. Writes   │
        │                     │              │  to Silver Schema.   │
        └──────────┬──────────┘              └───────────┬──────────┘
                   │                                     │
                   ▼                                     ▼
          ┌────────────────┐                    ┌─────────────────┐
          │ Bronze Schema  │                    │  Silver Schema  │
          │ (raw HL7 audit)│                    │ (parsed FHIR)   │
          └────────────────┘                    └────────┬────────┘
                                                         │
                                          ┌──────────────▼──────────────┐
                                          │  PYTHON PANDAS AUDITOR      │
                                          │  The Auditor. Connects to   │
                                          │  PostgreSQL. Scans Silver   │
                                          │  tables for logic errors    │
                                          │  (e.g. Male + Pregnant).    │
                                          │  Writes findings to         │
                                          │  Quality Logs.              │
                                          └──────┬──────────────────────┘
                                                 │
                                    ┌────────────▼────────────┐
                                    │     Quality Logs        │
                                    └────────────┬────────────┘
                                                 │
                                          ┌──────▼──────┐
                                          │ Gold Schema │
                                          │  (curated   │
                                          │   views)    │
                                          └──────┬──────┘
                                                 │
                                    ┌────────────▼────────────────┐
                                    │  PYTHON STREAMLIT DASHBOARD │
                                    │  The Face. Connects to      │
                                    │  PostgreSQL. Visualizes     │
                                    │  Gold Views and Quality     │
                                    │  Scores in real time.       │
                                    └─────────────────────────────┘
```

---

## Components

| Component | Technology | Role |
|---|---|---|
| **Hospital Simulator** | Python / kafka-python | Generates synthetic HL7 v2 messages in memory and publishes them directly to Kafka (no files written) |
| **Message Broker** | Apache Kafka | Decouples producers from consumers; topic `hospital-events-raw` fans out to multiple consumers |
| **Archiver** | Java | Consumes raw HL7 from Kafka and inserts it verbatim into the **Bronze** schema for audit |
| **Refiner** | Java / HAPI FHIR | Consumes raw HL7 from Kafka, parses it into FHIR R4 JSON, and writes structured records to the **Silver** schema |
| **Auditor** | Python / Pandas | Reads Silver schema, checks for clinical logic errors, writes findings to Quality Logs |
| **Database** | PostgreSQL | Three-schema medallion architecture: Bronze (raw), Silver (parsed), Gold (curated views) |
| **Dashboard** | Python / Streamlit | Reads Gold views and Quality Logs; renders real-time bed occupancy, admissions per hour, and triage alerts |

---

## Data Flow (Medallion Architecture)

```
Python Simulator  →  Kafka  →  Bronze (raw audit)
                      ↓
              Silver (FHIR-parsed, validated)
                      ↓
               Quality Logs (anomaly flags)
                      ↓
               Gold (curated SQL views)
                      ↓
            Streamlit Dashboard (live UI)
```

---

## Project Phases — Step by Step

### Phase 1 — Data Generation (Bronze Layer)

**Goal:** Simulate a real hospital continuously generating patient records and get those records safely stored for audit.

**What happens, step by step:**

```
Python Simulator
    │
    │  Builds HL7 v2 messages with:
    │    - MSH  (message header: timestamp, dept, message ID)
    │    - PID  (patient: ID, name, gender)
    │    - PV1  (visit: department, doctor, encounter ID)
    │    - DG1  (diagnosis: ICD-10 code + display name)
    │    - OBX  (vitals: heart rate + systolic blood pressure)
    │
    │  Publishes directly to Kafka topic: hospital-events-raw
    │  One message per patient, sent immediately as each record is built.
    │  No files are written. No File Watcher involved.
    ▼
Apache Kafka  [topic: hospital-events-raw]
    │
    │  Both consumers below read from this same topic independently.
    │  Kafka holds the message until both have consumed it.
    ▼
Raw-Zone Archiver  (Spring Boot / Apache Camel)
    │
    │  Reads the raw HL7 string exactly as-is.
    │  Runs one INSERT:
    │    INSERT INTO bronze.hl7_raw
    │      (message_type, raw_message_content, data_provenance, ingested_at)
    │    VALUES ('JSON', '<full HL7 string>', '{"source":"Python_Simulator_v2"}', NOW())
    ▼
bronze.hl7_raw  (PostgreSQL)
    Columns: raw_id | message_type | raw_message_content | ingested_at | data_provenance
    Purpose: Immutable audit log. Never modified. Regulatory requirement.
```

**Result of Phase 1:**
Every patient event is preserved verbatim. If something goes wrong downstream, we can always replay from Bronze.

**Current status:** ✅ Working — 100 patients loaded.

---

### Phase 2 — Data Refinement (Silver Layer)

**Goal:** Extract the clinical meaning from the raw HL7 text and store it in clean, queryable relational tables.

**What happens, step by step:**

```
Apache Kafka  [topic: hospital-events-raw]
    │
    │  Same messages — second consumer reads independently.
    ▼
FHIR Transformer Service  (Spring Boot / Apache Camel / HAPI FHIR)
    │
    │  Parses each HL7 segment:
    │    MSH  → message ID, sending department
    │    PID  → patient_id, patient_name, gender
    │    PV1  → encounter_id, department, doctor, admission_time
    │    DG1  → diagnosis code, diagnosis name
    │    OBX  → observation type, value, unit (heart rate, systolic BP)
    │
    │  Validates clinical ranges (e.g. heart rate 0–300 bpm is valid)
    │  Runs quality guardrails — flags anomalies to quality_logs
    │
    │  Writes to Silver:
    │    silver.patients    (patient_id, name, gender, birth_date)
    │    silver.encounters  (encounter_id, patient_id, dept, doctor, admission_time)
    │    silver.observations(encounter_id, patient_id, type, value, unit, recorded_at)
    │    silver.diagnoses   (encounter_id, patient_id, icd_code, diagnosis_name)
    ▼
silver.*  (PostgreSQL)
    Purpose: Structured, queryable clinical data. One row per patient/encounter/observation.
```

**Result of Phase 2:**
Raw text becomes structured data. A doctor can now query "all Sepsis patients admitted in the last 4 hours."

**Current status:** ⚠️ Partially working — Bronze receives data but Silver encounters/observations are empty. The Refiner needs fixes (next priority).

---

### Phase 3 — Data Quality (Quality Logs)

**Goal:** Automatically catch clinical data errors before they reach the dashboard and mislead doctors.

**What happens, step by step:**

```
Python Pandas Auditor  (runs on a schedule or on-demand)
    │
    │  Connects to PostgreSQL.
    │  Reads silver.patients + silver.encounters + silver.observations.
    │
    │  Runs quality rules, for example:
    │    - Heart rate < 20 or > 300 → physiologically impossible
    │    - Gender = Male + diagnosis = Pregnant → logical contradiction
    │    - Missing encounter for an observation → orphaned record
    │    - Duplicate patient IDs with different names → data integrity issue
    │
    │  For each violation, writes to silver.quality_logs:
    │    (check_name, record_id, severity, details, flagged_at)
    ▼
silver.quality_logs  (PostgreSQL)
    Purpose: Audit trail of data quality issues for clinical informaticists.
```

**Result of Phase 3:**
Doctors and data teams can trust what they see on the dashboard. Bad data is flagged before it causes harm.

**Current status:** ⏳ Not yet active — depends on Silver being populated first.

---

### Phase 4 — Gold Layer (Curated Views)

**Goal:** Join and aggregate the Silver tables into a single clean view that the dashboard can query with one call.

**What happens, step by step:**

```
PostgreSQL — Gold Schema
    │
    │  A SQL VIEW (not a table — always live, no extra storage):
    │
    │  CREATE VIEW gold.clinical_command_center AS
    │  SELECT
    │      e.admission_time,
    │      p.patient_name,
    │      p.gender,
    │      e.department,
    │      e.doctor,
    │      d.diagnosis_name  AS primary_diagnosis,
    │      o_hr.value        AS heart_rate,
    │      o_sbp.value       AS sys_bp,
    │      e.encounter_id
    │  FROM silver.encounters e
    │  JOIN silver.patients     p  ON p.patient_id    = e.patient_id
    │  JOIN silver.diagnoses    d  ON d.encounter_id  = e.encounter_id
    │  JOIN silver.observations o_hr  ON o_hr.encounter_id = e.encounter_id
    │                                AND o_hr.observation_type = 'Heart Rate'
    │  JOIN silver.observations o_sbp ON o_sbp.encounter_id = e.encounter_id
    │                                AND o_sbp.observation_type = 'Systolic BP';
    ▼
gold.clinical_command_center  (PostgreSQL VIEW)
    Purpose: One-stop shop for the dashboard. Joins five Silver tables into one clean row per patient.
```

**Result of Phase 4:**
The dashboard never writes complex JOIN queries. It calls one view and gets everything it needs.

**Current status:** ⏳ Not yet created — depends on Silver being populated first.

---

### Phase 5 — Dashboard (Live Clinical View)

**Goal:** Give medical staff a real-time visual command centre they can act on.

**What happens, step by step:**

```
Java REST API  (GoldController — Spring Boot)
    │
    │  GET /api/gold/command-center
    │  → SELECT * FROM gold.clinical_command_center
    │  → Returns JSON array of all current patients
    ▼
Python Streamlit Dashboard  (dashboard_app.py)
    │
    │  Fetches from http://localhost:8082/api/gold/command-center every 5s
    │
    │  Renders:
    │    KPI cards   → Total Occupancy | Critical Alerts | System Status
    │    Bar chart   → Patient Volume by Department
    │    Bar chart   → Diagnosis Distribution
    │    Data table  → All patients with triage colour coding:
    │                   🔴 RED    = Heart Rate > 100 OR Diagnosis = Sepsis
    │                   🟠 ORANGE = Acute MI or Hypertension
    │                   (white)  = Stable
    │
    │  Sidebar filters:
    │    - By Department (ICU / ER / Surgery / Radiology)
    │    - By Diagnosis
    │    - Show Critical Only toggle
    │    - Auto-retry on disconnect toggle
```

**What a doctor sees and can do:**

| Scenario | What the dashboard shows | What the doctor does |
|---|---|---|
| ICU is overloaded | ICU bar is highest on the capacity chart | Calls ward manager to prepare overflow beds |
| Sepsis patient admitted | Red row appears in the table instantly | Dispatches sepsis protocol team |
| Hypertension spike across ER | ER bar high + Hypertension prominent in diagnosis chart | Reviews triage queue, flags for senior review |
| Pipeline goes down | "Offline" status KPI, last known data shown in grey | Knows to check the pipeline, not trust stale data |

**Result of Phase 5:**
Medical staff have a single screen that shows what is happening in the hospital right now, without touching any database or waiting for a report.

**Current status:** ⚠️ Dashboard runs but shows no data — Gold view does not exist yet (blocked by Phase 2 and 4).

---

## What is working right now

| Phase | Component | Status | Notes |
|---|---|---|---|
| 1 | Python Simulator | ✅ Done | 100 patients, rich HL7 (dept, doctor, diagnosis, vitals) |
| 1 | Kafka ingestion | ✅ Done | Topic `hospital-events-raw` receiving messages |
| 1 | Bronze Archiver | ✅ Done | 100 rows in `bronze.hl7_raw` |
| 2 | Silver Refiner | ❌ Broken | `silver.encounters` and `silver.observations` are empty |
| 3 | Quality Auditor | ⏳ Blocked | Waiting on Silver data |
| 4 | Gold Views | ❌ Missing | `gold.clinical_command_center` view does not exist |
| 5 | Dashboard | ⚠️ Partial | Runs but shows no data (blocked by Phase 4) |

**Next priority:** Fix the Silver Refiner so it correctly parses the new HL7 messages (PV1, DG1, OBX×2) and populates all Silver tables — then create the Gold view — then the dashboard will light up.

---

## Services & Ports

| Service | Host Port | Notes |
|---|---|---|
| PostgreSQL | `5433` | `medistream_poc` database; user `admin` |
| Kafka | `9093` | External listener for local development |
| Kafka UI | `8081` | Confluent kafka-ui |
| Java API (Transformer) | `8082` | REST endpoint `/api/gold/command-center` |
| Streamlit Dashboard | `8501` | Dashboard UI |

---

## Running the Stack

Run each step in a **separate terminal tab** — the Java services are long-running processes.

```bash
# Step 1 — Start infrastructure (Kafka + PostgreSQL)
# Run once. Keep Docker Desktop open.
docker compose up -d
```

```bash
# Step 2 — Start the Bronze Archiver
# Listens to Kafka topic hospital-events-raw → writes raw HL7 to bronze.hl7_raw
cd raw-zone-archiver
JAVA_HOME=/Library/Java/JavaVirtualMachines/jdk-21.jdk/Contents/Home \
  java -jar target/raw-zone-archiver-1.0-SNAPSHOT.jar
# Leave this running. You will see: ✅ Landed in medistream_poc.bronze.hl7_raw
```

```bash
# Step 3 — Run the simulator (run this any time you want fresh patient data)
# Generates 100 patients → publishes directly to Kafka → Archiver picks them up
cd hospital-simulator
.venv/bin/python src/clinical_story_simulator.py
# This exits when done. You will see each patient printed to the console.
```

```bash
# Step 4 — Start the FHIR Transformer / Silver Refiner
# Listens to Kafka → parses HL7 → writes structured data to Silver schema
cd fhir-transformer-service
JAVA_HOME=/Library/Java/JavaVirtualMachines/jdk-21.jdk/Contents/Home \
  java -jar target/fhir-transformer-service-1.0-SNAPSHOT.jar
# Leave this running.
```

```bash
# Step 5 — Start the dashboard
cd dashboard
streamlit run dashboard_app.py
# Opens at http://localhost:8501
```

### Running the simulator manually from your IDE terminal

Make sure Docker is running, then in a terminal pointed at the project root:

```bash
cd /Users/joshuaalbert/MediStream/hospital-simulator
.venv/bin/python src/clinical_story_simulator.py
```

You will see 100 lines like:
```
[  1/100] Mark Snyder | ER        | Pneumonia         | HR=108 SBP=129
[  2/100] Angela Mcbride | ER     | Pneumonia         | HR=96  SBP=130
...
✅ Done — 100 HL7 messages sent to Kafka.
```

Each line = one HL7 message published to Kafka. If the Archiver is running, those rows appear in `bronze.hl7_raw` within a few seconds. You can verify in DBeaver by refreshing the `bronze.hl7_raw` table.
