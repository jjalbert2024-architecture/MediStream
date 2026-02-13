import streamlit as st
import pandas as pd
import requests
import time

# 1. Page Configuration
st.set_page_config(page_title="MediStream Clinical Cockpit", layout="wide")
st.title("🏥 MediStream: Real-Time Clinical Command Center")

# --- SIDEBAR FILTERS ---
st.sidebar.header("Clinical Filters")

# Select All / Clear All Logic
ALL_DEPTS = ["ICU", "ER", "SURGERY", "RADIOLOGY"]
if "selected_options" not in st.session_state:
    st.session_state["selected_options"] = ALL_DEPTS

# Initialize data memory so the screen doesn't go blank on error
if "last_valid_df" not in st.session_state:
    st.session_state["last_valid_df"] = pd.DataFrame()

def select_all(): st.session_state["selected_options"] = ALL_DEPTS
def clear_all(): st.session_state["selected_options"] = []

col1, col2 = st.sidebar.columns(2)
with col1: st.sidebar.button("✅ All", on_click=select_all)
with col2: st.sidebar.button("❌ None", on_click=clear_all)

selected_dept = st.sidebar.multiselect(
    "Filter by Department",
    options=ALL_DEPTS,
    key="selected_options"
)

show_critical_only = st.sidebar.toggle("⚠️ Show Critical Only", value=False)

# --- DATA FETCHING ---
API_URL = "http://localhost:8082/api/gold/command-center"
connection_status = "Unknown"

def fetch_data():
    global connection_status
    try:
        response = requests.get(API_URL, timeout=2) # 2 sec timeout
        if response.status_code == 200:
            connection_status = "Live"
            new_df = pd.DataFrame(response.json())
            # Update our memory
            st.session_state["last_valid_df"] = new_df
            return new_df
    except Exception:
        connection_status = "Offline"
        # Return the last known good data instead of crashing
        return st.session_state["last_valid_df"]

    return pd.DataFrame()

# Fetch data (or retrieve from memory if offline)
df = fetch_data()

# --- KPI METRICS (Top Row) ---
col1, col2, col3 = st.columns(3)

# 1. Active Patients Metric
col1.metric("Active Patients", len(df) if not df.empty else 0)

# 2. Critical Alerts Metric
critical_count = 0
if not df.empty:
    def is_critical_count(row):
        return row['heartRate'] > 100 or row['primaryDiagnosis'] == "Sepsis"
    critical_count = df[df.apply(is_critical_count, axis=1)].shape[0]
col2.metric("Critical Alerts", critical_count)

# 3. System Status Metric (The "Icon" you asked for)
if connection_status == "Live":
    col3.metric("System Status", "Live", "Connected", delta_color="normal")
else:
    col3.metric("System Status", "Offline", "- Pipeline Stopped", delta_color="inverse")

# --- OFFLINE WARNING BANNER ---
if connection_status == "Offline":
    st.warning("⚠️ Live data pipeline is paused. Showing last known patient status. Once the Hospital System reconnects, live data will resume.")

# --- MAIN DASHBOARD LOGIC ---
if not df.empty:
    # 1. Dept Cleanup
    df['dept_clean'] = df['department'].str.split().str[0]
    df = df[df['dept_clean'].isin(selected_dept)]

    # 2. Format Timestamps
    if 'admissionTime' in df.columns:
        df['admissionTime'] = pd.to_datetime(df['admissionTime']).dt.strftime('%H:%M:%S')

    # 3. Format Vitals
    if 'heartRate' in df.columns:
        df['heartRate'] = df['heartRate'].round(0).astype(int)
    if 'sysBp' in df.columns:
        df['sysBp'] = df['sysBp'].round(0).astype(int)

    # 4. Critical Filters
    def is_critical(row):
        return row['heartRate'] > 100 or row['primaryDiagnosis'] == "Sepsis"
    def is_warning(row):
        return row['primaryDiagnosis'] in ["Acute MI", "Hypertension"]

    if show_critical_only:
        df = df[df.apply(lambda x: is_critical(x) or is_warning(x), axis=1)]

    # --- LEGEND ---
    st.markdown("""
    <style>
    .legend-box { padding: 5px; border-radius: 5px; font-weight: bold; display: inline-block; margin-right: 10px; }
    .critical { background-color: #ff4b4b; color: white; }
    .warning { background-color: #ffa500; color: black; }
    </style>
    <div>
        <span class='legend-box critical'>🔴 CRITICAL (Sepsis / HR > 100)</span>
        <span class='legend-box warning'>🟠 WARNING (Acute MI / Hypertension)</span>
    </div>
    <br>
    """, unsafe_allow_html=True)

    # --- DISPLAY TABLE ---
    display_df = df[[
        'admissionTime', 'patientName', 'gender', 'department',
        'doctor', 'primaryDiagnosis', 'heartRate', 'sysBp'
    ]].rename(columns={
        'admissionTime': 'Admitted',
        'patientName': 'Patient Name',
        'gender': 'Gender',
        'department': 'Location',
        'doctor': 'Provider',
        'primaryDiagnosis': 'Diagnosis',
        'heartRate': 'HR (bpm)',
        'sysBp': 'BP (sys)'
    })

    def color_triage(row):
        if row['HR (bpm)'] > 100 or row['Diagnosis'] == "Sepsis":
            return ['background-color: #ff4b4b; color: white'] * len(row)
        elif row['Diagnosis'] in ["Acute MI", "Hypertension"]:
            return ['background-color: #ffa500; color: black'] * len(row)
        return [''] * len(row)

    st.dataframe(
        display_df.style.apply(color_triage, axis=1),
        use_container_width=True,
        hide_index=True
    )

# --- AUTO REFRESH ---
time.sleep(5)
st.rerun()