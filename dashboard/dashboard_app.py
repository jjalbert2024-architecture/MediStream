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

# New: High Risk Toggle
show_critical_only = st.sidebar.toggle("⚠️ Show Critical Only", value=False)

# --- DATA FETCHING ---
API_URL = "http://localhost:8082/api/gold/command-center"

def fetch_data():
    try:
        response = requests.get(API_URL)
        if response.status_code == 200:
            return pd.DataFrame(response.json())
        return pd.DataFrame()
    except Exception as e:
        st.error(f"Connection Error: {e}")
        return pd.DataFrame()

df = fetch_data()

if not df.empty:
    # --- DATA CLEANING & FORMATTING (Addressing your feedback) ---

    # 1. Dept Cleanup
    df['dept_clean'] = df['department'].str.split().str[0]
    df = df[df['dept_clean'].isin(selected_dept)]

    # 2. Format Timestamps (Clean Time only)
    df['admissionTime'] = pd.to_datetime(df['admissionTime']).dt.strftime('%H:%M:%S')

    # 3. Format Vitals (Remove decimals)
    df['heartRate'] = df['heartRate'].round(0).astype(int)
    df['sysBp'] = df['sysBp'].round(0).astype(int)

    # 4. Critical Logic Helper
    def is_critical(row):
        return row['heartRate'] > 100 or row['primaryDiagnosis'] == "Sepsis"

    def is_warning(row):
        return row['primaryDiagnosis'] in ["Acute MI", "Hypertension"]

    # Filter for "Critical Only" Toggle
    if show_critical_only:
        df = df[df.apply(lambda x: is_critical(x) or is_warning(x), axis=1)]

    # --- KPI METRICS ---
    col1, col2, col3 = st.columns(3)
    col1.metric("Active Patients", len(df))
    # Count actually critical patients in the current view
    critical_count = df[df.apply(is_critical, axis=1)].shape[0]
    col2.metric("Critical Alerts", critical_count)
    col3.metric("System Status", "Live", delta="Connected")

    # --- LEGEND (Addressing "Why is it red?") ---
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

    # --- MAIN TABLE ---
    # Rename Columns for Readability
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

    # Apply Color Logic
    def color_triage(row):
        # We must map back to the original logical conditions,
        # but since we renamed columns, we check values directly or map via index if needed.
        # Easier way: The row here is the DISPLAY row.

        # Check Critical
        if row['HR (bpm)'] > 100 or row['Diagnosis'] == "Sepsis":
            return ['background-color: #ff4b4b; color: white'] * len(row)
        # Check Warning
        elif row['Diagnosis'] in ["Acute MI", "Hypertension"]:
            return ['background-color: #ffa500; color: black'] * len(row)
        return [''] * len(row)

    st.dataframe(
        display_df.style.apply(color_triage, axis=1),
        use_container_width=True,
        hide_index=True
    )

    # --- AUTO REFRESH LOGIC ---
    time.sleep(5)  # Wait 5 seconds
    st.rerun()     # Force reload

else:
    st.warning("Waiting for data pipeline... Ensure Simulator & Transformer are running.")
    time.sleep(5)
    st.rerun()