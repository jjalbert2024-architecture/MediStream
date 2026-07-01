import os
import streamlit as st
import pandas as pd
import requests
import time
from datetime import datetime

# --- CONSTANTS ---
# Defaults to localhost for local dev; set GOLD_API_URL when running in Docker
API_URL = os.environ.get("GOLD_API_URL", "http://localhost:8083/api/gold/command-center")
REFRESH_RATE = 5  # seconds
ALL_DEPTS = ["ICU", "ER", "SURGERY", "RADIOLOGY"]
ALL_DIAGNOSES = ["Sepsis", "Acute MI", "Hypertension", "Pneumonia", "Type 2 Diabetes"]

# --- MODULE 1: PAGE CONFIGURATION ---
def setup_page():
    st.set_page_config(page_title="MediStream Clinical Cockpit", layout="wide")
    st.markdown("""
        <style>
            .block-container { padding-top: 1.5rem; padding-bottom: 1rem; max-width: 1400px; }
            div[data-testid="stVerticalBlockBorderWrapper"] {
                border-radius: 14px !important;
            }

            /* Instant custom tooltip — shows on hover AND on click/tap */
            .ms-tooltip {
                position: relative;
                cursor: help;
                border-bottom: 1px dotted #9ca3af;
            }
            .ms-tooltip .ms-tooltip-text {
                visibility: hidden;
                opacity: 0;
                transition: opacity 0.08s ease-in;
                position: absolute;
                bottom: 130%;
                left: 50%;
                transform: translateX(-50%);
                background: #1f2937;
                color: #fff;
                padding: 6px 10px;
                border-radius: 6px;
                font-size: 0.72rem;
                font-weight: 400;
                white-space: nowrap;
                z-index: 1000;
                pointer-events: none;
            }
            .ms-tooltip:hover .ms-tooltip-text,
            .ms-tooltip.ms-tooltip-active .ms-tooltip-text {
                visibility: visible;
                opacity: 1;
            }
        </style>
        <script>
            // Click/tap toggles the tooltip (in addition to hover) — helps touch devices too
            document.addEventListener('click', function(e) {
                document.querySelectorAll('.ms-tooltip').forEach(function(el) {
                    if (el.contains(e.target)) {
                        el.classList.toggle('ms-tooltip-active');
                    } else {
                        el.classList.remove('ms-tooltip-active');
                    }
                });
            });
        </script>
    """, unsafe_allow_html=True)

# --- MODULE 2: SESSION STATE ---
def initialize_session_state():
    if "last_valid_df" not in st.session_state:
        st.session_state["last_valid_df"] = pd.DataFrame()

# --- MODULE 2b: HEADER (title only — status moved to footer) ---
def render_header():
    st.markdown("## 🏥 MediStream Clinical Command Center")

# --- MODULE 2c: FILTER BAR (bordered card, one horizontal row) ---
def render_filter_bar():
    with st.container(border=True):
        dept_col, diag_col, gender_col, search_col = st.columns([2, 2, 1.5, 2])

        with dept_col:
            selected_depts = st.multiselect(
                "Department", options=ALL_DEPTS, default=[], placeholder="All departments"
            )

        with diag_col:
            selected_diagnoses = st.multiselect(
                "Diagnosis", options=ALL_DIAGNOSES, default=[], placeholder="All diagnoses"
            )

        with gender_col:
            selected_genders = st.multiselect(
                "Gender", options=["M", "F"], default=[], placeholder="All"
            )

        with search_col:
            search_name = st.text_input("Search Patient", placeholder="🔍 Patient name")

    return selected_depts, selected_diagnoses, selected_genders, search_name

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

# --- MODULE 4b: TRIAGE CLASSIFICATION (single source of truth) ---
def is_critical(row):
    return row.get('heartRate', 0) > 100 or row.get('primaryDiagnosis') == "Sepsis"

def is_warning(row):
    return row.get('primaryDiagnosis') in ["Acute MI", "Hypertension"]

# --- MODULE 4c: FILTERING (demographic/search filters — shared by KPIs, charts, and table) ---
def apply_base_filters(df, selected_depts, selected_diagnoses, selected_genders, search_name):
    """Applies department/diagnosis/gender/search filters. Triage (critical/warning) is applied separately
    so the KPI counts always reflect this base selection, regardless of toggle state."""
    if df.empty:
        return df

    df_f = df.copy()

    if 'dept_clean' in df_f.columns and selected_depts:
        df_f = df_f[df_f['dept_clean'].isin(selected_depts)]

    if 'primaryDiagnosis' in df_f.columns and selected_diagnoses:
        df_f = df_f[df_f['primaryDiagnosis'].isin(selected_diagnoses)]

    if 'gender' in df_f.columns and selected_genders:
        df_f = df_f[df_f['gender'].isin(selected_genders)]

    if search_name and 'patientName' in df_f.columns:
        df_f = df_f[df_f['patientName'].str.contains(search_name, case=False, na=False)]

    return df_f

# --- MODULE 4d: TRIAGE FILTERING (applied on top of the base filters for charts/table) ---
def apply_triage_filter(df, show_critical, show_warning):
    if df.empty:
        return df

    has_triage_cols = {'heartRate', 'primaryDiagnosis'}.issubset(df.columns)
    if not has_triage_cols:
        return df

    if show_critical and show_warning:
        return df[df.apply(lambda x: is_critical(x) or is_warning(x), axis=1)]
    elif show_critical:
        return df[df.apply(is_critical, axis=1)]
    elif show_warning:
        return df[df.apply(lambda x: is_warning(x) and not is_critical(x), axis=1)]

    return df

# --- MODULE 5: UI RENDERING ---
def render_kpis(df):
    """KPI strip with Critical/Warning toggles inline, right next to the counts they control."""
    critical_count = 0
    warning_count = 0
    if not df.empty and {'heartRate', 'primaryDiagnosis'}.issubset(df.columns):
        critical_count = df[df.apply(is_critical, axis=1)].shape[0]
        warning_count = df[df.apply(lambda x: is_warning(x) and not is_critical(x), axis=1)].shape[0]
    active_count = len(df) if not df.empty else 0

    with st.container(border=True):
        occ_col, crit_num_col, warn_num_col, crit_toggle_col, warn_toggle_col = st.columns(
            [1.6, 1.6, 1.6, 1, 1]
        )

        with occ_col:
            st.markdown(f"""
                <span style="font-size:1.6rem; font-weight:700;">{active_count}</span>
                <span style="font-size:0.8rem; color:#6b7280; margin-left:6px;">Total Occupancy</span>
            """, unsafe_allow_html=True)

        with crit_num_col:
            st.markdown(f"""
                <span style="font-size:1.6rem; font-weight:700; color:#c0392b;">{critical_count}</span>
                <span class="ms-tooltip" style="font-size:0.8rem; color:#6b7280; margin-left:6px;">Critical Alerts
                    <span class="ms-tooltip-text">Heart rate above 100 bpm, or a Sepsis diagnosis</span>
                </span>
            """, unsafe_allow_html=True)

        with warn_num_col:
            st.markdown(f"""
                <span style="font-size:1.6rem; font-weight:700; color:#b7791f;">{warning_count}</span>
                <span class="ms-tooltip" style="font-size:0.8rem; color:#6b7280; margin-left:6px;">Warning Alerts
                    <span class="ms-tooltip-text">Diagnosis of Acute MI or Hypertension, without meeting the Critical threshold</span>
                </span>
            """, unsafe_allow_html=True)

        with crit_toggle_col:
            st.markdown(
                "<div style='font-size:0.75rem; color:#c0392b; font-weight:600;'>🔴 Critical</div>",
                unsafe_allow_html=True
            )
            show_critical = st.toggle("Critical Only", value=False, label_visibility="collapsed", key="critical_toggle")

        with warn_toggle_col:
            st.markdown(
                "<div style='font-size:0.75rem; color:#b7791f; font-weight:600;'>🟠 Warning</div>",
                unsafe_allow_html=True
            )
            show_warning = st.toggle("Warning Only", value=False, label_visibility="collapsed", key="warning_toggle")

    return show_critical, show_warning

def render_charts(df):
    st.markdown("#### 📊 Hospital Capacity Analytics")
    chart1, chart2 = st.columns(2)

    with chart1:
        with st.container(border=True):
            st.caption("Patient Volume by Department")
            if 'dept_clean' in df.columns:
                dept_counts = df['dept_clean'].value_counts().reset_index()
                dept_counts.columns = ['Department', 'Patient Count']
                st.bar_chart(dept_counts.set_index('Department'), color="#0068c9")
            else:
                st.info("Waiting for data...")

    with chart2:
        with st.container(border=True):
            st.caption("Diagnosis Distribution")
            if 'primaryDiagnosis' in df.columns:
                diag_counts = df['primaryDiagnosis'].value_counts().reset_index()
                diag_counts.columns = ['Diagnosis', 'Count']
                st.bar_chart(diag_counts.set_index('Diagnosis'), color="#ffaa00")

def render_table(df_display):
    st.markdown("""
    <div style="display:flex; align-items:center; gap:12px; margin-bottom:6px;">
        <span style="font-size:1.25rem; font-weight:600;">🩺 Patient Roster</span>
        <span style="color:#d1d5db;">|</span>
        <span style='background-color:#ff4b4b; color:white; padding:3px 10px; border-radius:6px; font-weight:600; font-size:0.8rem;'>🔴 CRITICAL</span>
        <span style='background-color:#ffa500; color:black; padding:3px 10px; border-radius:6px; font-weight:600; font-size:0.8rem;'>🟠 WARNING</span>
    </div>
    """, unsafe_allow_html=True)

    if df_display.empty:
        st.info("No patients match the current filters.")
        return

    # --- Column Renaming & Styling ---
    cols_map = {
        'admissionTime': 'Admitted', 'patientName': 'Patient Name', 'gender': 'Gender',
        'department': 'Location', 'doctor': 'Provider', 'primaryDiagnosis': 'Diagnosis',
        'heartRate': 'HR (bpm)', 'sysBp': 'BP (sys)'
    }

    valid_cols = [c for c in cols_map.keys() if c in df_display.columns]
    final_table = df_display[valid_cols].rename(columns=cols_map)
    final_table.index = range(1, len(final_table) + 1)
    final_table.index.name = "#"

    def color_triage(row):
        try:
            if row['HR (bpm)'] > 100 or row['Diagnosis'] == "Sepsis":
                return ['background-color: #ff4b4b; color: white'] * len(row)
            elif row['Diagnosis'] in ["Acute MI", "Hypertension"]:
                return ['background-color: #ffa500; color: black'] * len(row)
        except: pass
        return [''] * len(row)

    st.dataframe(final_table.style.apply(color_triage, axis=1), use_container_width=True, hide_index=False)

def render_footer(status):
    """Production-standard connection status: dot + last-updated timestamp, tucked away in a footer."""
    now = datetime.now().strftime('%H:%M:%S')
    st.markdown("<div style='margin-top:8px;'></div>", unsafe_allow_html=True)
    if status == "Live":
        st.caption(f"🟢 Live — last updated {now}")
    else:
        st.caption(f"🔴 Offline — showing last known data as of {now}")

# --- MAIN CONTROLLER ---
def main():
    setup_page()
    initialize_session_state()

    # 1. Fetch & Process Data
    raw_df, status = fetch_data()
    clean_df = process_data(raw_df)

    # 2. Header
    render_header()

    # 3. Filter Bar (department / diagnosis / gender / search)
    selected_depts, selected_diagnoses, selected_genders, search_name = render_filter_bar()

    # 4. Handle Offline State
    if status == "Offline":
        st.error("🛑 **Connection Lost:** Live pipeline paused. Showing last known status.")
        if st.button("🔄 Retry Connection Now", type="primary"):
            st.rerun()

    # 5. Apply base filters, render KPI strip (captures Critical/Warning toggles),
    #    then apply the triage filter on top for the charts and table.
    if not clean_df.empty:
        base_filtered_df = apply_base_filters(
            clean_df, selected_depts, selected_diagnoses, selected_genders, search_name
        )
        show_critical, show_warning = render_kpis(base_filtered_df)
        triage_filtered_df = apply_triage_filter(base_filtered_df, show_critical, show_warning)

        render_charts(triage_filtered_df)
        render_table(triage_filtered_df)

    # 6. Footer: connection status + timestamp
    render_footer(status)

    # 7. Auto-Refresh Loop (only while Live — no point auto-retrying an offline pipeline forever)
    if status == "Live":
        time.sleep(REFRESH_RATE)
        st.rerun()

# --- ENTRY POINT ---
if __name__ == "__main__":
    main()
