# 🏥 MediStream

**A real-time clinical data pipeline that turns legacy HL7 v2 hospital feeds into a live FHIR R4 command center.**

Hospitals still run on decades-old HL7 v2 messaging. MediStream ingests those raw feeds, validates and transforms them into modern FHIR-structured data, catches clinical data-quality errors automatically, and surfaces everything on a live dashboard — all in real time, all traceable back to the original message.

![img.png](img.png)

---

## Why this exists

Legacy HL7 v2 and modern FHIR-based analytics don't speak the same language. Every hospital that wants real-time bed occupancy, triage alerts, or clinical quality monitoring has to solve this exact translation problem — usually with expensive integration engines (Rhapsody, Mirth Connect) that are hard to customize.

MediStream is a from-scratch, open reference implementation of that translation layer, built on the same **medallion architecture** (Bronze → Silver → Gold) used in modern data platforms, adapted for the compliance and audit requirements of clinical data.

## Who benefits

| Role | What they get |
|---|---|
| **Charge nurses / ward managers** | Live bed occupancy by department, at a glance |
| **Attending physicians** | Instant triage colour-coding — critical (red) and warning (orange) patients surface automatically |
| **Clinical informaticists** | Automated data-quality auditing — missing fields, out-of-range vitals, and clinical logic contradictions are flagged, not silently ignored |
| **Compliance teams** | Every original HL7 message is preserved verbatim in an immutable audit layer |

---

## How it works

```
Python Simulator
       |
       v
   Apache Kafka
       |
   +---+---+
   |       |
   v       v
Archiver  Transformer
   |         |
   v         v
 Bronze    Silver
(audit)  (parsed FHIR)
             |
             v
   Python Quality Auditor
    (flags clinical anomalies)
             |
             v
   Gold (curated SQL view)
             |
             v
 Streamlit Dashboard (live UI)
```

**Bronze → Silver → Gold**, the same pattern used by modern data lakehouses:

- **Bronze** — every HL7 v2 message stored exactly as received. Nothing is ever modified. This is the audit trail regulators require.
- **Silver** — HL7 segments (MSH, PID, PV1, DG1, OBX) parsed into structured, validated relational tables. Clinical range guardrails (e.g. heart rate, blood pressure) block physiologically impossible values before they land here.
- **Gold** — a single curated SQL view joining patients, encounters, diagnoses, and observations — exactly what the dashboard needs, with no client-side joins.

A full architecture diagram is in [`MediStream-Architecture.drawio`](MediStream-Architecture.drawio) — open it at [app.diagrams.net](https://app.diagrams.net).

---

## Tech Stack

| Layer | Technology |
|---|---|
| Message broker | Apache Kafka |
| Ingestion / transformation | Java 21, Spring Boot, Apache Camel, HAPI FHIR |
| Data quality auditing | Python, Pandas, SQLAlchemy |
| Database | PostgreSQL (three-schema medallion layout) |
| Dashboard | Python, Streamlit |
| Synthetic data generation | Python, Faker, kafka-python |
| Infrastructure | Docker Compose |

---

## Quick Start

The entire stack — Kafka, ZooKeeper, PostgreSQL, the Archiver, the FHIR Transformer, and the Dashboard — is fully containerized and starts with one command. The database schema (Bronze/Silver/Gold tables + the Gold view) is created automatically on first run via `init.sql`.

```bash
docker compose up -d
# → Dashboard live at http://localhost:8501
# → Gold REST API at http://localhost:8083/api/gold/command-center
```

The Simulator and Quality Auditor are one-shot jobs, run on demand:

```bash
# Generate a patient cohort (80 good + 20 intentionally bad records) → publishes to Kafka
docker compose --profile tools run --rm hospital-simulator

# Scan Silver tables for clinical anomalies → writes to silver.quality_logs
docker compose --profile tools run --rm quality-gate
```

<details>
<summary>Running services locally instead of in Docker (for development)</summary>

```bash
# Requires Java 21 — set JAVA_HOME if your default JDK is older
export JAVA_HOME=/Library/Java/JavaVirtualMachines/jdk-21.jdk/Contents/Home

cd raw-zone-archiver && java -jar target/raw-zone-archiver-1.0-SNAPSHOT.jar
cd fhir-transformer-service && java -jar target/fhir-transformer-service-1.0-SNAPSHOT.jar
cd hospital-simulator && .venv/bin/python src/clinical_story_simulator.py
cd quality-gate && .venv/bin/python src/inspector.py
cd dashboard && .venv/bin/streamlit run dashboard_app.py
```
</details>

---

## Project Structure

```
MediStream/
├── docker-compose.yml          # Full stack: Kafka, ZooKeeper, Postgres, Archiver, Transformer, Dashboard
├── init.sql                    # Bronze/Silver/Gold schema, auto-run on first Postgres startup
├── hospital-simulator/         # Synthetic HL7 v2 patient generator → Kafka  (Dockerfile included)
├── raw-zone-archiver/          # Java/Camel — Kafka → Bronze (raw audit)     (Dockerfile included)
├── fhir-transformer-service/   # Java/Camel/HAPI FHIR — Kafka → Silver + Gold API (Dockerfile included)
├── quality-gate/               # Python — Silver quality auditor            (Dockerfile included)
├── dashboard/                  # Streamlit — live clinical command center   (Dockerfile included)
└── MediStream-Architecture.drawio
```

---

## What's Next

- **SMART on FHIR authorization** — OAuth2 launch flow for real EHR integration
- **FHIR Subscription notifications** — push-based change notifications replacing polling
