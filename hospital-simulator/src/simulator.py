import time
import os
import random
import datetime

# Configuration
# To this (absolute path to your root folder):
OUTPUT_DIR = "/Users/joshuaalbert/MediStream/incoming_data"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Clinical Data Dictionaries
DEPARTMENTS = [
    ("ICU", ["101", "102", "103", "104"]),
    ("ER", ["201", "202", "203", "204"]),
    ("SURGERY", ["301", "302", "303", "304"]),
    ("RADIOLOGY", ["401", "402", "403", "404"])
]

DOCTORS = [
    ("320", "FLETCHER"), ("455", "HOUSE"), ("102", "GREY"),
    ("909", "SHEPHERD"), ("888", "YANG")
]

DIAGNOSES = [
    ("I10", "Hypertension"), ("E11.9", "Type 2 Diabetes"),
    ("J18.9", "Pneumonia"), ("A41.9", "Sepsis"), ("I21.9", "Acute MI")
]

MEDICATIONS = [
    ("RX101", "Atenolol", "50mg"), ("RX102", "Metformin", "500mg"),
    ("RX103", "Amoxicillin", "250mg"), ("RX104", "Heparin", "5000U")
]

def generate_hl7_message():
    timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    msg_control_id = f"MSG{random.randint(10000, 99999)}"

    # 1. Random Demographics
    mrn = str(random.randint(100000, 999999))
    family_name = random.choice(["SMITH", "JOHNSON", "WILLIAMS", "BROWN", "JONES", "GARCIA", "MILLER", "DAVIS"])
    given_name = random.choice(["JAMES", "MARY", "ROBERT", "PATRICIA", "JOHN", "JENNIFER", "MICHAEL", "LINDA"])
    gender = random.choice(["M", "F"])
    dob = f"{random.randint(1950, 2000)}{random.randint(1, 12):02d}{random.randint(1, 28):02d}"

    # 2. Random Clinical Location & Doctor
    dept, rooms = random.choice(DEPARTMENTS)
    room = random.choice(rooms)
    doc_id, doc_name = random.choice(DOCTORS)

    # 3. Random Diagnosis & Vitals
    diag_code, diag_name = random.choice(DIAGNOSES)
    med_code, med_name, med_dose = random.choice(MEDICATIONS)
    heart_rate = random.randint(60, 110)
    sys_bp = random.randint(110, 160)
    dia_bp = random.randint(70, 100)

    # 4. Construct Segments
    msh = f"MSH|^~\\&|HOSP_SIM|PYTHON|LISTENER|JAVA|{timestamp}||ADT^A01|{msg_control_id}|P|2.3"
    pid = f"PID|||{mrn}^^^MRN||{family_name}^{given_name}||{dob}|{gender}"
    pv1 = f"PV1||I|{dept}^{room}^1||||{doc_id}^{doc_name}||||||||||||{random.randint(1000,9999)}"

    # NEW: Clinical Segments
    dg1 = f"DG1|1||{diag_code}^{diag_name}|||A"  # Diagnosis
    obx1 = f"OBX|1|NM|8867-4^Heart Rate||{heart_rate}|bpm||||F"  # Vitals (HR)
    obx2 = f"OBX|2|NM|85354-9^BP Systolic||{sys_bp}|mmHg||||F"   # Vitals (BP)
    rxe = f"RXE|1|^{med_code}^{med_name}^{med_dose}||{med_dose}|||||||Give 1" # Meds

    return f"{msh}\r{pid}\r{pv1}\r{dg1}\r{obx1}\r{obx2}\r{rxe}"

def main():
    print("🏥 Clinical Simulator Started... (Press Ctrl+C to stop)")
    try:
        while True:
            hl7_msg = generate_hl7_message()
            filename = f"msg_{int(time.time()*1000)}.hl7"
            filepath = os.path.join(OUTPUT_DIR, filename)

            with open(filepath, "w") as f:
                f.write(hl7_msg)

            print(f"💊 Generated Clinical Snapshot: {filename}")
            time.sleep(5)  # Generate one message every 5 seconds
    except KeyboardInterrupt:
        print("\n🛑 Simulator Stopped.")

if __name__ == "__main__":
    main()