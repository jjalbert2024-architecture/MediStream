import os
import random
import uuid
from datetime import datetime, timedelta
from faker import Faker
from kafka import KafkaProducer

# --- CONFIGURATION ---
# KAFKA_BROKER defaults to localhost for local dev; set to "kafka:9092" when running in Docker
KAFKA_BROKER   = os.environ.get("KAFKA_BROKER", "localhost:9093")
KAFKA_TOPIC    = "hospital-events-raw"
GOOD_PATIENTS  = 80
BAD_PATIENTS   = 20

fake = Faker()

# --- CLINICAL REFERENCE DATA ---
DEPARTMENTS = ["ICU", "ER", "SURGERY", "RADIOLOGY"]

DOCTORS = {
    "ICU":       ["Dr. Sarah Chen",   "Dr. Marcus Webb"],
    "ER":        ["Dr. Priya Nair",   "Dr. James Okafor"],
    "SURGERY":   ["Dr. Elena Russo",  "Dr. Ahmed Hassan"],
    "RADIOLOGY": ["Dr. Linda Park",   "Dr. Carlos Reyes"],
}

# (ICD-10 code, display name, typical HR range, typical SBP range)
DIAGNOSES = [
    ("A41.9", "Sepsis",           (100, 140), (70,  95)),
    ("I21.9", "Acute MI",         (90,  120), (100, 140)),
    ("I10",   "Hypertension",     (70,  95),  (140, 180)),
    ("J18.9", "Pneumonia",        (85,  115), (100, 130)),
    ("E11.9", "Type 2 Diabetes",  (65,  90),  (120, 160)),
]


# ── HL7 BUILDERS ──────────────────────────────────────────────

def _admit_ts():
    """Random admission time within the past 24 hours."""
    return datetime.now() - timedelta(hours=random.uniform(0, 24))

def _encounter_id():
    return str(uuid.uuid4())[:8].upper()

def build_good_hl7(patient_id, first, last, gender, dept, doctor,
                   diag_code, diag_name, hr, sbp, encounter_id, admitted):
    ts    = admitted.strftime("%Y%m%d%H%M")
    g     = "M" if gender == "Male" else "F"
    hr_f  = "H" if hr  > 100 else "N"
    sbp_f = "H" if sbp > 120 else ("L" if sbp < 90 else "N")
    return "\n".join([
        f"MSH|^~\\&|BedsideMonitor|{dept}|MediStream|System|{ts}||ADT^A01|{encounter_id}|P|2.5",
        f"PID|1||{patient_id}||{last}^{first}|||{g}",
        f"PV1|1|I|{dept}^^^MediStream||{encounter_id}||{doctor}",
        f"DG1|1||{diag_code}^{diag_name}^I10|||A",
        f"OBX|1|NM|8867-4^Heart Rate^LN||{hr}|bpm|60-100|{hr_f}|||F",
        f"OBX|2|NM|8480-6^Systolic BP^LN||{sbp}|mmHg|90-120|{sbp_f}|||F",
    ])


# ── BAD RECORD FACTORIES ──────────────────────────────────────

def bad_hr_too_high(patient_id, first, last, dept, doctor, admitted):
    """HR = 350 bpm — Java guardrails will block this from Silver."""
    ts  = admitted.strftime("%Y%m%d%H%M")
    enc = _encounter_id()
    return "\n".join([
        f"MSH|^~\\&|BedsideMonitor|{dept}|MediStream|System|{ts}||ADT^A01|{enc}|P|2.5",
        f"PID|1||{patient_id}||{last}^{first}|||M",
        f"PV1|1|I|{dept}^^^MediStream||{enc}||{doctor}",
        f"DG1|1||I10^Hypertension^I10|||A",
        f"OBX|1|NM|8867-4^Heart Rate^LN||350|bpm|60-100|H|||F",
        f"OBX|2|NM|8480-6^Systolic BP^LN||145|mmHg|90-120|H|||F",
    ]), enc, "HR=350 (too high — Java blocks)"

def bad_sbp_too_low(patient_id, first, last, dept, doctor, admitted):
    """SBP = 20 mmHg — Java guardrails will block this from Silver."""
    ts  = admitted.strftime("%Y%m%d%H%M")
    enc = _encounter_id()
    return "\n".join([
        f"MSH|^~\\&|BedsideMonitor|{dept}|MediStream|System|{ts}||ADT^A01|{enc}|P|2.5",
        f"PID|1||{patient_id}||{last}^{first}|||F",
        f"PV1|1|I|{dept}^^^MediStream||{enc}||{doctor}",
        f"DG1|1||A41.9^Sepsis^I10|||A",
        f"OBX|1|NM|8867-4^Heart Rate^LN||110|bpm|60-100|H|||F",
        f"OBX|2|NM|8480-6^Systolic BP^LN||20|mmHg|90-120|L|||F",
    ]), enc, "SBP=20 (too low — Java blocks)"

def bad_missing_gender(patient_id, first, last, dept, doctor,
                       diag_code, diag_name, hr, sbp, admitted):
    """PID-8 is blank — reaches Silver, Python Rule 6 flags it."""
    ts  = admitted.strftime("%Y%m%d%H%M")
    enc = _encounter_id()
    hr_f  = "H" if hr  > 100 else "N"
    sbp_f = "H" if sbp > 120 else "N"
    return "\n".join([
        f"MSH|^~\\&|BedsideMonitor|{dept}|MediStream|System|{ts}||ADT^A01|{enc}|P|2.5",
        f"PID|1||{patient_id}||{last}^{first}|||",       # gender blank
        f"PV1|1|I|{dept}^^^MediStream||{enc}||{doctor}",
        f"DG1|1||{diag_code}^{diag_name}^I10|||A",
        f"OBX|1|NM|8867-4^Heart Rate^LN||{hr}|bpm|60-100|{hr_f}|||F",
        f"OBX|2|NM|8480-6^Systolic BP^LN||{sbp}|mmHg|90-120|{sbp_f}|||F",
    ]), enc, "Gender missing (Python Rule 6)"

def bad_missing_doctor(patient_id, first, last, dept,
                       diag_code, diag_name, hr, sbp, admitted):
    """PV1-7 is blank — reaches Silver, Python Rule 7 flags it."""
    ts  = admitted.strftime("%Y%m%d%H%M")
    enc = _encounter_id()
    g   = random.choice(["M", "F"])
    hr_f  = "H" if hr  > 100 else "N"
    sbp_f = "H" if sbp > 120 else "N"
    return "\n".join([
        f"MSH|^~\\&|BedsideMonitor|{dept}|MediStream|System|{ts}||ADT^A01|{enc}|P|2.5",
        f"PID|1||{patient_id}||{last}^{first}|||{g}",
        f"PV1|1|I|{dept}^^^MediStream||{enc}||",         # doctor blank
        f"DG1|1||{diag_code}^{diag_name}^I10|||A",
        f"OBX|1|NM|8867-4^Heart Rate^LN||{hr}|bpm|60-100|{hr_f}|||F",
        f"OBX|2|NM|8480-6^Systolic BP^LN||{sbp}|mmHg|90-120|{sbp_f}|||F",
    ]), enc, "Doctor missing (Python Rule 7)"

def bad_sepsis_low_hr(patient_id, first, last, dept, doctor, admitted):
    """Sepsis with HR=75 — reaches Silver, Python Rule 9 flags it."""
    ts  = admitted.strftime("%Y%m%d%H%M")
    enc = _encounter_id()
    g   = random.choice(["M", "F"])
    return "\n".join([
        f"MSH|^~\\&|BedsideMonitor|{dept}|MediStream|System|{ts}||ADT^A01|{enc}|P|2.5",
        f"PID|1||{patient_id}||{last}^{first}|||{g}",
        f"PV1|1|I|{dept}^^^MediStream||{enc}||{doctor}",
        f"DG1|1||A41.9^Sepsis^I10|||A",
        f"OBX|1|NM|8867-4^Heart Rate^LN||{random.randint(60,90)}|bpm|60-100|N|||F",
        f"OBX|2|NM|8480-6^Systolic BP^LN||{random.randint(80,100)}|mmHg|90-120|N|||F",
    ]), enc, "Sepsis + low HR (Python Rule 9)"

def bad_no_diagnosis(patient_id, first, last, dept, doctor, hr, sbp, admitted):
    """No DG1 segment — reaches Silver, Python Rule 5 flags encounter with no diagnosis."""
    ts  = admitted.strftime("%Y%m%d%H%M")
    enc = _encounter_id()
    g   = random.choice(["M", "F"])
    hr_f  = "H" if hr  > 100 else "N"
    sbp_f = "H" if sbp > 120 else "N"
    return "\n".join([
        f"MSH|^~\\&|BedsideMonitor|{dept}|MediStream|System|{ts}||ADT^A01|{enc}|P|2.5",
        f"PID|1||{patient_id}||{last}^{first}|||{g}",
        f"PV1|1|I|{dept}^^^MediStream||{enc}||{doctor}",
        # DG1 intentionally omitted
        f"OBX|1|NM|8867-4^Heart Rate^LN||{hr}|bpm|60-100|{hr_f}|||F",
        f"OBX|2|NM|8480-6^Systolic BP^LN||{sbp}|mmHg|90-120|{sbp_f}|||F",
    ]), enc, "No DG1 segment (Python Rule 5)"


# ── COHORT GENERATORS ────────────────────────────────────────

def make_patient():
    gender = random.choice(["Male", "Female"])
    dept   = random.choice(DEPARTMENTS)
    icd, name, hr_r, sbp_r = random.choice(DIAGNOSES)
    return {
        "patient_id": str(random.randint(100000, 999999)),
        "first":      fake.first_name_male() if gender == "Male" else fake.first_name_female(),
        "last":       fake.last_name(),
        "gender":     gender,
        "dept":       dept,
        "doctor":     random.choice(DOCTORS[dept]),
        "diag_code":  icd,
        "diag_name":  name,
        "hr":         random.randint(*hr_r),
        "sbp":        random.randint(*sbp_r),
        "admitted":   _admit_ts(),
    }

def generate_good(n):
    records = []
    for _ in range(n):
        p   = make_patient()
        enc = _encounter_id()
        hl7 = build_good_hl7(
            p["patient_id"], p["first"], p["last"], p["gender"],
            p["dept"], p["doctor"], p["diag_code"], p["diag_name"],
            p["hr"], p["sbp"], enc, p["admitted"],
        )
        records.append((hl7, enc, p["first"], p["last"], p["dept"],
                        p["diag_name"], p["hr"], p["sbp"], "GOOD"))
    return records

def generate_bad():
    records = []
    # 4 × HR too high (Java blocks)
    for _ in range(4):
        p = make_patient()
        hl7, enc, label = bad_hr_too_high(
            p["patient_id"], p["first"], p["last"], p["dept"], p["doctor"], p["admitted"])
        records.append((hl7, enc, p["first"], p["last"], p["dept"], "—", 350, "—", label))

    # 3 × SBP too low (Java blocks)
    for _ in range(3):
        p = make_patient()
        hl7, enc, label = bad_sbp_too_low(
            p["patient_id"], p["first"], p["last"], p["dept"], p["doctor"], p["admitted"])
        records.append((hl7, enc, p["first"], p["last"], p["dept"], "—", "—", 20, label))

    # 4 × missing gender (Python Rule 6)
    for _ in range(4):
        p = make_patient()
        hl7, enc, label = bad_missing_gender(
            p["patient_id"], p["first"], p["last"], p["dept"], p["doctor"],
            p["diag_code"], p["diag_name"], p["hr"], p["sbp"], p["admitted"])
        records.append((hl7, enc, p["first"], p["last"], p["dept"],
                        p["diag_name"], p["hr"], p["sbp"], label))

    # 4 × missing doctor (Python Rule 7)
    for _ in range(4):
        p = make_patient()
        hl7, enc, label = bad_missing_doctor(
            p["patient_id"], p["first"], p["last"], p["dept"],
            p["diag_code"], p["diag_name"], p["hr"], p["sbp"], p["admitted"])
        records.append((hl7, enc, p["first"], p["last"], p["dept"],
                        p["diag_name"], p["hr"], p["sbp"], label))

    # 3 × Sepsis + low HR (Python Rule 9)
    for _ in range(3):
        p = make_patient()
        hl7, enc, label = bad_sepsis_low_hr(
            p["patient_id"], p["first"], p["last"], p["dept"], p["doctor"], p["admitted"])
        records.append((hl7, enc, p["first"], p["last"], p["dept"],
                        "Sepsis", "60-90", "—", label))

    # 2 × no diagnosis (Python Rule 5)
    for _ in range(2):
        p = make_patient()
        hl7, enc, label = bad_no_diagnosis(
            p["patient_id"], p["first"], p["last"], p["dept"], p["doctor"],
            p["hr"], p["sbp"], p["admitted"])
        records.append((hl7, enc, p["first"], p["last"], p["dept"],
                        "MISSING", p["hr"], p["sbp"], label))

    return records


# ── MAIN ────────────────────────────────────────────────────

def main():
    print("🔌 Connecting to Kafka at", KAFKA_BROKER)
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BROKER,
        value_serializer=lambda v: v.encode("utf-8"),
    )

    good_records = generate_good(GOOD_PATIENTS)
    bad_records  = generate_bad()
    all_records  = good_records + bad_records
    random.shuffle(all_records)   # mix good and bad so they arrive interleaved

    total = len(all_records)
    print(f"\n🏥 Publishing {GOOD_PATIENTS} good + {BAD_PATIENTS} bad = {total} records "
          f"to '{KAFKA_TOPIC}'\n")

    good_sent = bad_sent = 0
    for i, rec in enumerate(all_records, start=1):
        hl7, enc, first, last, dept, diag, hr, sbp, label = rec
        tag = "✅" if label == "GOOD" else "⚠️ "
        print(f"  [{i:>3}/{total}] {tag} {first} {last:<18} | {dept:<9} | "
              f"{str(diag):<18} | HR={str(hr):<4} SBP={str(sbp):<4} | {label}")
        producer.send(KAFKA_TOPIC, value=hl7)
        if label == "GOOD": good_sent += 1
        else: bad_sent += 1

    producer.flush()
    producer.close()

    print(f"\n✅ Done — {good_sent} good + {bad_sent} bad records sent to Kafka.")
    print("   Expected Silver: ~93  (80 good + 13 bad that pass Java guardrails)")
    print("   Expected blocked by Java: 7  (4 high HR + 3 low SBP → quality_logs)")
    print("   Expected Python audit flags: 13 violations across Rules 5, 6, 7, 9")


if __name__ == "__main__":
    main()
