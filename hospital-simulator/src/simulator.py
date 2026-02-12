import time
import random
import os
import datetime
from faker import Faker

# --- CONFIGURATION ---
# Path to the shared folder (Relative to where this script runs)
OUTPUT_DIR = "../../incoming_data"
GENERATION_SPEED_SECONDS = 3

fake = Faker()

# Ensure the directory exists (Safety check)
os.path.abspath(OUTPUT_DIR)
os.makedirs(OUTPUT_DIR, exist_ok=True)

def generate_hl7_message():
    """
    Constructs a synthetic HL7 v2.3 ADT A01 (Admission) message.
    """
    # 1. Generate Random Patient Data
    patient_id = str(random.randint(100000, 999999))
    visit_id = str(random.randint(1000, 9999))
    first_name = fake.first_name().upper()
    last_name = fake.last_name().upper()
    dob = fake.date_of_birth(minimum_age=10, maximum_age=90).strftime('%Y%m%d')
    gender = random.choice(['M', 'F'])

    timestamp = datetime.datetime.now().strftime('%Y%m%d%H%M%S')

    # 2. Build HL7 Segments
    # MSH: Message Header
    msg_ctrl_id = f"MSG{random.randint(10000, 99999)}"
    msh = f"MSH|^~\\&|HOSP_SIM|PYTHON|LISTENER|JAVA|{timestamp}||ADT^A01|{msg_ctrl_id}|P|2.3"

    # PID: Patient Identification
    pid = f"PID|||{patient_id}^^^MRN||{last_name}^{first_name}||{dob}|{gender}"

    # PV1: Patient Visit (Location info)
    dept = random.choice(['ER', 'ICU', 'RADIOLOGY', 'SURGERY'])
    room = random.randint(100, 500)
    bed = random.randint(1, 4)
    doctor_id = str(random.randint(100, 999))

    #pv1 = f"PV1||I|{dept}^{room}^{bed}||||{doctor_id}^{fake.last_name().upper()}"
    #visit_id never used, but now put a fix for it
    pv1 = f"PV1||I|{dept}^{room}^{bed}||||{doctor_id}^{fake.last_name().upper()}||||||||||||{visit_id}"

    # 3. Join with Carriage Return (Standard HL7 delimiter)
    return f"{msh}\r{pid}\r{pv1}"

def run():
    print(f"🏥 Hospital Simulator Started...")
    print(f"📂 Targeted Drop Zone: {os.path.abspath(OUTPUT_DIR)}")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            msg = generate_hl7_message()

            # Generate unique filename: msg_TIMESTAMP.hl7
            filename = f"msg_{int(time.time()*1000)}.hl7"
            filepath = os.path.join(OUTPUT_DIR, filename)

            # Write the file
            with open(filepath, "w") as f:
                f.write(msg)

            print(f" -> [SENT] {filename} | Patient: {msg.split('|')[16].split('^')[0]}")

            time.sleep(GENERATION_SPEED_SECONDS)

    except KeyboardInterrupt:
        print("\n🛑 Simulation Stopped.")

if __name__ == "__main__":
    run()