import streamlit as st
import pandas as pd
import requests

# 1. Page Configuration
st.set_page_config(page_title="MediStream Clinical Cockpit", layout="wide")
st.title("🏥 MediStream: Real-Time Clinical Command Center")
#------------------------------------------------------

# 2. Sidebar for Filters
# --- SIDEBAR WITH SELECT ALL / CLEAR ALL ---
st.sidebar.header("Clinical Filters")

# 1. Define the options
ALL_DEPTS = ["ICU", "ER", "SURGERY", "RADIOLOGY"]

# 2. Initialize the "memory" (Session State) if it doesn't exist
if "selected_options" not in st.session_state:
    st.session_state["selected_options"] = ALL_DEPTS

# 3. Define what the buttons do (Callbacks)
def select_all():
    st.session_state["selected_options"] = ALL_DEPTS

def clear_all():
    st.session_state["selected_options"] = []

# 4. Show the buttons side-by-side
col1, col2 = st.sidebar.columns(2)
with col1:
    st.sidebar.button("✅ Select All", on_click=select_all)
with col2:
    st.sidebar.button("❌ Clear All", on_click=clear_all)

# 5. The Actual Dropdown (Connected to the state)
selected_dept = st.sidebar.multiselect(
    "Filter by Department",
    options=ALL_DEPTS,
    key="selected_options"  # This magic key connects the widget to the buttons!
)
#------------------------------------------------------

# 3. Data Fetching Logic
API_URL = "http://localhost:8082/api/gold/command-center"

def fetch_data():
    try:
        response = requests.get(API_URL)
        return pd.DataFrame(response.json())
    except Exception as e:
        st.error(f"Failed to connect to Java API: {e}")
        return pd.DataFrame()

df = fetch_data()

if not df.empty:
    # --- Data Cleaning ---
    # Filter based on sidebar
    df['dept_clean'] = df['department'].str.split().str[0]
    df = df[df['dept_clean'].isin(selected_dept)]

    # 4. KPI Top Row
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Active Patients", len(df))
    col2.metric("Critical Alerts", len(df[df['heartRate'] > 100]))
    col3.metric("System Status", "Live", delta="Connected")

    # 5. Triage Coloring Logic
    def color_triage(row):
        # Red for Sepsis or high Heart Rate
        if row['heartRate'] > 100 or row['primaryDiagnosis'] == "Sepsis":
            return ['background-color: #ff4b4b; color: white'] * len(row)
        # Yellow for Hypertension or Acute MI
        elif row['primaryDiagnosis'] in ["Acute MI", "Hypertension"]:
            return ['background-color: #ffa500; color: black'] * len(row)
        return [''] * len(row)

    # 6. Main Dashboard Table
    st.subheader("Patient Status Monitor")
    styled_df = df.style.apply(color_triage, axis=1)
    st.dataframe(styled_df, use_container_width=True, hide_index=True)

    # 7. Vital Trends (Placeholder for tomorrow)
    st.write("---")
    st.caption("Auto-refreshing every 5 seconds...")
else:
    st.warning("Waiting for clinical data pipeline to start...")

# Auto-refresh hack
# st.empty()
# st.rerun() # Use with caution or a timer