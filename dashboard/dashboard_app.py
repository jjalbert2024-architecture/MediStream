import streamlit as st
import pandas as pd
import requests
import time

# 1. Page Configuration
st.set_page_config(page_title="MediStream Clinical Cockpit", layout="wide")
st.title("🏥 MediStream: Real-Time Clinical Command Center")

# --- SIDEBAR FILTERS ---
st.sidebar.header("Clinical Filters")

# Initialize Session State
if "selected_options" not in st.session_state:
    st.session_state["selected_options"] = ["ICU", "ER", "SURGERY", "RADIOLOGY"]
if "last_valid_df" not in st.session_state:
    st.session_state["last_valid_df"] = pd.DataFrame()

# Select All / Clear All Logic
def select_all(): st.session_state["selected_options"] = ["ICU", "ER", "SURGERY", "RADIOLOGY"]
def clear_all(): st.session_state["selected_options"] = []

col1, col2 = st.sidebar.columns(2)
with col1: st.sidebar.button("✅ All", on_click=select_all)
with col2: st.sidebar.button("❌ None", on_click=clear_all)

selected_dept = st.sidebar.multiselect(
    "Filter by Department",
    options=["ICU", "ER", "SURGERY", "RADIOLOGY"],
    key="selected_options"
)

show_critical_only = st.sidebar.toggle("⚠️ Show Critical Only", value=False)
st.sidebar.divider()
auto_reconnect = st.sidebar.toggle("🔄 Auto-retry on disconnect", value=False, help="Keep trying to connect automatically")

# --- DATA FETCHING ---
API_URL = "http://localhost:8082/api/gold/command-center"
connection_status = "Unknown"

def fetch_data():
    global connection_status
    try:
        response = requests.get(API_URL, timeout=2)
        if response.status_code == 200:
            connection_status = "Live"
            new_df = pd.DataFrame(response.json())
            st.session_state["last_valid_df"] = new_df
            return new_df
    except Exception:
        connection_status = "Offline"
        return st.session_state["last_valid_df"]
    return pd.DataFrame()

df = fetch_data()

# --- TOP LEVEL STATUS & CONTROLS ---
# Only show the Error Banner if we are truly offline
if connection_status == "Offline":
    alert_col1, alert_col2 = st.columns([3, 1])
    with alert_col1:
        st.error("🛑 **Connection Lost:** Live data pipeline is paused. Showing last known status.")
    with alert_col2:
        if st.button("🔄 Retry Connection Now", type="primary", use_container_width=True):
            st.rerun()

# --- KPI METRICS ---
# This is the ONLY place metrics should be defined
kpi1, kpi2, kpi3 = st.columns(3)

# Metric 1: Active Patients
active_count = len(df) if not df.empty else 0
kpi1.metric("Active Patients", active_count)

# Metric 2: Critical Alerts
critical_count = 0
if not df.empty and {'heartRate', 'primaryDiagnosis'}.issubset(df.columns):
    def is_critical_count(row):
        return row['heartRate'] > 100 or row['primaryDiagnosis'] == "Sepsis"
    critical_count = df[df.apply(is_critical_count, axis=1)].shape[0]

kpi2.metric("Critical Alerts", critical_count)

# Metric 3: System Status (The ONLY one)
if connection_status == "Live":
    kpi3.metric("System Status", "Live", "Connected", delta_color="normal")
else:
    kpi3.metric("System Status", "Offline", "- Pipeline Stopped", delta_color="normal")

# --- MAIN TABLE RENDERING ---
if not df.empty:
    # 1. Filtering
    if 'department' in df.columns:
        df['dept_clean'] = df['department'].str.split().str[0]
        df = df[df['dept_clean'].isin(selected_dept)]

    # 2. Formatting
    if 'admissionTime' in df.columns:
        df['admissionTime'] = pd.to_datetime(df['admissionTime']).dt.strftime('%H:%M:%S')
    if 'heartRate' in df.columns:
        df['heartRate'] = df['heartRate'].round(0).astype(int)
    if 'sysBp' in df.columns:
        df['sysBp'] = df['sysBp'].round(0).astype(int)

    # 3. Critical Filter
    def is_critical(row): return row['heartRate'] > 100 or row['primaryDiagnosis'] == "Sepsis"
    def is_warning(row): return row['primaryDiagnosis'] in ["Acute MI", "Hypertension"]

    if show_critical_only:
        df = df[df.apply(lambda x: is_critical(x) or is_warning(x), axis=1)]

    # 4. Legend
    st.markdown("""
    <style>
    .legend-box { padding: 5px; border-radius: 5px; font-weight: bold; display: inline-block; margin-right: 10px; }
    .critical { background-color: #ff4b4b; color: white; }
    .warning { background-color: #ffa500; color: black; }
    </style>
    <div style="margin-bottom: 10px; margin-top: 10px;">
        <span class='legend-box critical'>🔴 CRITICAL (Sepsis / HR > 100)</span>
        <span class='legend-box warning'>🟠 WARNING (Acute MI / Hypertension)</span>
    </div>
    """, unsafe_allow_html=True)

    # 5. Display Table
    cols_to_show = ['admissionTime', 'patientName', 'gender', 'department',
                    'doctor', 'primaryDiagnosis', 'heartRate', 'sysBp']

    valid_cols = [c for c in cols_to_show if c in df.columns]
    display_df = df[valid_cols].rename(columns={
        'admissionTime': 'Admitted', 'patientName': 'Patient Name', 'gender': 'Gender',
        'department': 'Location', 'doctor': 'Provider', 'primaryDiagnosis': 'Diagnosis',
        'heartRate': 'HR (bpm)', 'sysBp': 'BP (sys)'
    })

    def color_triage(row):
        try:
            if row['HR (bpm)'] > 100 or row['Diagnosis'] == "Sepsis":
                return ['background-color: #ff4b4b; color: white'] * len(row)
            elif row['Diagnosis'] in ["Acute MI", "Hypertension"]:
                return ['background-color: #ffa500; color: black'] * len(row)
        except: pass
        return [''] * len(row)

    st.dataframe(display_df.style.apply(color_triage, axis=1), use_container_width=True, hide_index=True)

# --- REFRESH LOGIC ---
if connection_status == "Live":
    time.sleep(5)
    st.rerun()
elif auto_reconnect:
    time.sleep(5)
    st.rerun()