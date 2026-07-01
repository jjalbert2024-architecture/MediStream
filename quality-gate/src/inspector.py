"""
MediStream Quality Auditor
--------------------------
Reads Silver tables, runs clinical and structural quality rules,
and writes every violation to silver.quality_logs.

Run any time after the Silver Refiner has processed messages:
  cd quality-gate
  .venv/bin/python src/inspector.py
"""

import os
import pandas as pd
from sqlalchemy import create_engine, text
from datetime import datetime

# --- CONNECTION ---
# Defaults to localhost for local dev; set DATABASE_URL when running in Docker
DB_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg2://admin:password123@localhost:5433/medistream_poc"
)
engine = create_engine(DB_URL)

# --- HELPERS ---
violation_count = 0

def log_violation(conn, table_name, record_id, rule, severity):
    """Write one violation row to silver.quality_logs."""
    global violation_count
    provenance = f'{{"source": "Python_Quality_Auditor", "checked_at": "{datetime.now().isoformat()}"}}'
    conn.execute(text("""
        INSERT INTO silver.quality_logs
            (table_name, record_id, rule_violated, log_severity, data_provenance, logged_at)
        VALUES
            (:tbl, :rid, :rule, :sev, CAST(:prov AS jsonb), NOW())
    """), {"tbl": table_name, "rid": str(record_id), "rule": rule,
           "sev": severity, "prov": provenance})
    violation_count += 1
    print(f"  ⚠️  [{severity}] {table_name} | {record_id} | {rule}")


def section(title):
    print(f"\n{'─' * 60}")
    print(f"  {title}")
    print(f"{'─' * 60}")


# --- LOAD SILVER TABLES ---
def load_tables():
    patients     = pd.read_sql("SELECT * FROM silver.patients",     engine)
    encounters   = pd.read_sql("SELECT * FROM silver.encounters",   engine)
    observations = pd.read_sql("SELECT * FROM silver.observations", engine)
    diagnoses    = pd.read_sql("SELECT * FROM silver.diagnoses",    engine)
    return patients, encounters, observations, diagnoses


# ══════════════════════════════════════════════════════════════
#  RULE SET
# ══════════════════════════════════════════════════════════════

def check_heart_rate_range(observations, conn):
    """Heart Rate must be between 20 and 300 bpm."""
    section("Rule 1 — Heart Rate physiological range (20–300 bpm)")
    hr = observations[observations["observation_type"] == "Heart Rate"]
    bad = hr[(hr["observation_value"] < 20) | (hr["observation_value"] > 300)]
    if bad.empty:
        print("  ✅ All heart rates within range.")
    for _, row in bad.iterrows():
        log_violation(conn, "observations", row["encounter_id"],
                      f"Heart Rate {row['observation_value']} bpm outside safe range 20–300",
                      "ERROR")


def check_systolic_bp_range(observations, conn):
    """Systolic BP must be between 40 and 300 mmHg."""
    section("Rule 2 — Systolic BP physiological range (40–300 mmHg)")
    sbp = observations[observations["observation_type"] == "Systolic BP"]
    bad = sbp[(sbp["observation_value"] < 40) | (sbp["observation_value"] > 300)]
    if bad.empty:
        print("  ✅ All systolic BP values within range.")
    for _, row in bad.iterrows():
        log_violation(conn, "observations", row["encounter_id"],
                      f"Systolic BP {row['observation_value']} mmHg outside safe range 40–300",
                      "ERROR")


def check_orphaned_observations(observations, encounters, conn):
    """Every observation must have a matching encounter."""
    section("Rule 3 — Orphaned observations (no matching encounter)")
    valid_enc = set(encounters["encounter_id"])
    orphans = observations[~observations["encounter_id"].isin(valid_enc)]
    if orphans.empty:
        print("  ✅ No orphaned observations.")
    for _, row in orphans.iterrows():
        log_violation(conn, "observations", row["encounter_id"],
                      "Observation has no matching encounter in silver.encounters",
                      "ERROR")


def check_encounters_missing_observations(encounters, observations, conn):
    """Every encounter must have at least one observation."""
    section("Rule 4 — Encounters with no observations")
    enc_with_obs = set(observations["encounter_id"])
    missing = encounters[~encounters["encounter_id"].isin(enc_with_obs)]
    if missing.empty:
        print("  ✅ All encounters have at least one observation.")
    for _, row in missing.iterrows():
        log_violation(conn, "encounters", row["encounter_id"],
                      "Encounter has no observations recorded",
                      "WARNING")


def check_encounters_missing_diagnosis(encounters, diagnoses, conn):
    """Every encounter must have a diagnosis."""
    section("Rule 5 — Encounters with no diagnosis")
    enc_with_diag = set(diagnoses["encounter_id"])
    missing = encounters[~encounters["encounter_id"].isin(enc_with_diag)]
    if missing.empty:
        print("  ✅ All encounters have a diagnosis.")
    for _, row in missing.iterrows():
        log_violation(conn, "encounters", row["encounter_id"],
                      "Encounter has no diagnosis recorded in silver.diagnoses",
                      "WARNING")


def check_missing_gender(patients, conn):
    """Every patient must have a gender recorded."""
    section("Rule 6 — Patients with missing gender")
    bad = patients[patients["gender"].isna() | (patients["gender"].str.strip() == "")]
    if bad.empty:
        print("  ✅ All patients have gender recorded.")
    for _, row in bad.iterrows():
        log_violation(conn, "patients", row["patient_id"],
                      "Patient is missing gender (PID-8 was blank)",
                      "WARNING")


def check_missing_attending_physician(encounters, conn):
    """Every encounter must have an attending physician."""
    section("Rule 7 — Encounters with no attending physician")
    bad = encounters[
        encounters["attending_physician"].isna() |
        (encounters["attending_physician"].str.strip() == "")
    ]
    if bad.empty:
        print("  ✅ All encounters have an attending physician.")
    for _, row in bad.iterrows():
        log_violation(conn, "encounters", row["encounter_id"],
                      "Encounter has no attending physician recorded (PV1-7 was blank)",
                      "WARNING")


def check_duplicate_patient_names(patients, conn):
    """Two different patient_ids should not share the exact same name."""
    section("Rule 8 — Duplicate patient names across different IDs")
    dupes = patients[patients.duplicated(subset=["patient_name"], keep=False)]
    if dupes.empty:
        print("  ✅ No duplicate patient names found.")
    for _, row in dupes.iterrows():
        log_violation(conn, "patients", row["patient_id"],
                      f"Patient name '{row['patient_name']}' appears under multiple patient IDs",
                      "WARNING")


def check_sepsis_with_normal_hr(encounters, observations, diagnoses, conn):
    """
    Clinical logic: Sepsis patients typically present with elevated heart rate (> 90).
    Flag if a Sepsis patient has HR <= 90 — may indicate data entry error or
    compensated shock that needs review.
    """
    section("Rule 9 — Sepsis patients with unexpectedly normal heart rate (≤ 90 bpm)")
    sepsis_enc = set(
        diagnoses[diagnoses["diagnosis_description"] == "Sepsis"]["encounter_id"]
    )
    hr_obs = observations[observations["observation_type"] == "Heart Rate"]
    sepsis_hr = hr_obs[hr_obs["encounter_id"].isin(sepsis_enc)]
    low_hr = sepsis_hr[sepsis_hr["observation_value"] <= 90]
    if low_hr.empty:
        print("  ✅ All Sepsis patients have elevated heart rate.")
    for _, row in low_hr.iterrows():
        log_violation(conn, "observations", row["encounter_id"],
                      f"Sepsis patient has unexpectedly low HR={int(row['observation_value'])} bpm — verify",
                      "WARNING")


# ══════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════

def main():
    global violation_count
    print("=" * 60)
    print("  MediStream Quality Auditor")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    patients, encounters, observations, diagnoses = load_tables()

    print(f"\n📊 Silver snapshot:")
    print(f"   Patients:     {len(patients)}")
    print(f"   Encounters:   {len(encounters)}")
    print(f"   Observations: {len(observations)}")
    print(f"   Diagnoses:    {len(diagnoses)}")

    with engine.begin() as conn:
        check_heart_rate_range(observations, conn)
        check_systolic_bp_range(observations, conn)
        check_orphaned_observations(observations, encounters, conn)
        check_encounters_missing_observations(encounters, observations, conn)
        check_encounters_missing_diagnosis(encounters, diagnoses, conn)
        check_missing_gender(patients, conn)
        check_missing_attending_physician(encounters, conn)
        check_duplicate_patient_names(patients, conn)
        check_sepsis_with_normal_hr(encounters, observations, diagnoses, conn)

    print(f"\n{'=' * 60}")
    if violation_count == 0:
        print("  ✅ AUDIT PASSED — 0 violations found. Silver data is clean.")
    else:
        print(f"  ⚠️  AUDIT COMPLETE — {violation_count} violation(s) logged to silver.quality_logs")
    print("=" * 60)


if __name__ == "__main__":
    main()
