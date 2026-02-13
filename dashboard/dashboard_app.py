import streamlit as st
import pandas as pd
import requests
import time

# --- CONSTANTS ---
API_URL = "http://localhost:8082/api/gold/command-center"
REFRESH_RATE = 5  # seconds

# --- MODULE 1: PAGE CONFIGURATION ---
def setup_page():
    st.set_page_config(page_title="MediStream Clinical Cockpit", layout="wide")
    st.title("🏥 MediStream: Real-Time Clinical Command Center")

# --- MODULE 2: SESSION STATE & SIDEBAR ---
def initialize_session_state():
    if "selected_options" not in st.session_state:
        st.session_state["selected_options"] = ["ICU", "ER", "SURGERY", "RADIOLOGY"]
    if "last_valid_df" not in st.session_state:
        st.session_state["last_valid_df"] = pd.DataFrame()

def render_sidebar():
    st.sidebar.header("Clinical Filters")

    # Callback functions for buttons
    def select_all(): st.session_state["selected_options"] = ["ICU", "ER", "SURGERY", "RADIOLOGY"]
    def clear_all(): st.session_state["selected_options"] = []

    # Action Buttons
    col1, col2 = st.sidebar.columns(2)
    with col1: st.sidebar.button("✅ All", on_click=select_all)
    with col2: st.sidebar.button("❌ None", on_click=clear_all)

    # Department Filter
    selected_depts = st.sidebar.multiselect(
        "Filter by Department",
        options=["ICU", "ER", "SURGERY", "RADIOLOGY"],
        key="selected_options"
    )

    # Toggles
    show_critical = st.sidebar.toggle("⚠️ Show Critical Only", value=False)
    st.sidebar.divider()
    auto_retry = st.sidebar.toggle("🔄 Auto-retry on disconnect", value=False)

    return selected_depts, show_critical, auto_retry

# --- MODULE 3: DATA INGESTION ---
def fetch_data():
    """Fetches data from Java API with error handling and fallback."""
    try:
        response = requests.get(API_URL, timeout=2)
        if response.status_code == 200:
            new_df = pd.DataFrame(response.json())
            st.session_state["last_valid_df"] = new_df
            return new_df, "Live"
    except Exception:
        # On failure, return the last known good data
        return st.session_state["last_valid_df"], "Offline"

    return pd.DataFrame(), "Unknown"

# --- MODULE 4: DATA PROCESSING ---
def process_data(df):
    """Cleans and formats the raw dataframe for display."""
    if df.empty:
        return df

    # 1. Create clean Department column
    if 'department' in df.columns:
        df['dept_clean'] = df['department'].str.split().str[0]

    # 2. Format Vitals & Time
    if 'admissionTime' in df.columns:
        df['admissionTime'] = pd.to_datetime(df['admissionTime']).dt.strftime('%H:%M:%S')

    for col in ['heartRate', 'sysBp']:
        if col in df.columns:
            df[col] = df[col].round(0).astype(int)

    return df

# --- MODULE 5: UI RENDERING ---
def render_kpis(df, status):
    kpi1, kpi2, kpi3 = st.columns(3)

    # KPI 1: Occupancy
    active_count = len(df) if not df.empty else 0
    kpi1.metric("Total Occupancy", active_count)

    # KPI 2: Critical Count
    critical_count = 0
    if not df.empty and {'heartRate', 'primaryDiagnosis'}.issubset(df.columns):
        def is_critical(row):
            return row['heartRate'] > 100 or row['primaryDiagnosis'] == "Sepsis"
        critical_count = df[df.apply(is_critical, axis=1)].shape[0]
    kpi2.metric("Critical Alerts", critical_count)

    # KPI 3: System Status
    if status == "Live":
        kpi3.metric("System Status", "Live", "Connected", delta_color="normal")
    else:
        kpi3.metric("System Status", "Offline", "- Pipeline Stopped", delta_color="normal")

def render_charts(df):
    st.markdown("### 📊 Hospital Capacity Analytics")
    chart1, chart2 = st.columns(2)

    with chart1:
        st.caption("Patient Volume by Department")
        if 'dept_clean' in df.columns:
            dept_counts = df['dept_clean'].value_counts().reset_index()
            dept_counts.columns = ['Department', 'Patient Count']
            st.bar_chart(dept_counts.set_index('Department'), color="#0068c9")
        else:
            st.info("Waiting for data...")

    with chart2:
        st.caption("Diagnosis Distribution")
        if 'primaryDiagnosis' in df.columns:
            diag_counts = df['primaryDiagnosis'].value_counts().reset_index()
            diag_counts.columns = ['Diagnosis', 'Count']
            st.bar_chart(diag_counts.set_index('Diagnosis'), color="#ffaa00")

    st.divider()

def render_table(df, selected_depts, show_critical):
    if df.empty:
        return

    # Filter Logic
    if 'dept_clean' in df.columns:
        df_display = df[df['dept_clean'].isin(selected_depts)].copy()
    else:
        df_display = df.copy()

    def is_critical(row): return row['heartRate'] > 100 or row['primaryDiagnosis'] == "Sepsis"
    def is_warning(row): return row['primaryDiagnosis'] in ["Acute MI", "Hypertension"]

    if show_critical:
        df_display = df_display[df_display.apply(lambda x: is_critical(x) or is_warning(x), axis=1)]

    # Legend
    st.markdown("""
    <div style="margin-bottom: 10px;">
        <span style='background-color: #ff4b4b; color: white; padding: 4px; border-radius: 4px; font-weight: bold; margin-right: 8px;'>🔴 CRITICAL</span>
        <span style='background-color: #ffa500; color: black; padding: 4px; border-radius: 4px; font-weight: bold;'>🟠 WARNING</span>
    </div>
    """, unsafe_allow_html=True)

    # Column Renaming
    cols_map = {
        'admissionTime': 'Admitted', 'patientName': 'Patient Name', 'gender': 'Gender',
        'department': 'Location', 'doctor': 'Provider', 'primaryDiagnosis': 'Diagnosis',
        'heartRate': 'HR (bpm)', 'sysBp': 'BP (sys)'
    }

    # Dynamic Column Selection
    valid_cols = [c for c in cols_map.keys() if c in df_display.columns]
    final_table = df_display[valid_cols].rename(columns=cols_map)

    # Styling Logic
    def color_triage(row):
        try:
            if row['HR (bpm)'] > 100 or row['Diagnosis'] == "Sepsis":
                return ['background-color: #ff4b4b; color: white'] * len(row)
            elif row['Diagnosis'] in ["Acute MI", "Hypertension"]:
                return ['background-color: #ffa500; color: black'] * len(row)
        except: pass
        return [''] * len(row)

    st.dataframe(final_table.style.apply(color_triage, axis=1), use_container_width=True, hide_index=True)

# --- MAIN CONTROLLER ---
def main():
    setup_page()
    initialize_session_state()

    # 1. Render Sidebar & Get User Inputs
    selected_depts, show_critical, auto_retry = render_sidebar()

    # 2. Fetch & Process Data
    raw_df, status = fetch_data()
    clean_df = process_data(raw_df)

    # 3. Handle Offline State
    if status == "Offline":
        st.error("🛑 **Connection Lost:** Live pipeline paused. Showing last known status.")
        if st.button("🔄 Retry Connection Now", type="primary"):
            st.rerun()

    # 4. Render Dashboard Components
    if not clean_df.empty:
        render_kpis(clean_df, status)
        render_charts(clean_df)
        render_table(clean_df, selected_depts, show_critical)

    # 5. Auto-Refresh Loop
    if status == "Live":
        time.sleep(REFRESH_RATE)
        st.rerun()
    elif auto_retry:
        time.sleep(REFRESH_RATE)
        st.rerun()

# --- ENTRY POINT ---
if __name__ == "__main__":
    main()