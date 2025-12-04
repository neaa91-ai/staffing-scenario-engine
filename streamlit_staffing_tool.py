"""
Updated Streamlit Staffing Scenario Engine and GitHub packaging

This canvas contains a ready-to-upload GitHub repo layout. Files included below (each as separate code blocks):

- README.md (how to deploy to GitHub + Streamlit Cloud)
- requirements.txt
- .gitignore
- LICENSE (MIT)
- streamlit_staffing_tool.py (app)

How to use:
1. Copy each file into the root of a new local folder named `staffing-scenario-engine`.
2. Follow the step-by-step instructions in the README or in the chat below to push to GitHub and deploy to Streamlit Cloud.

"""

import streamlit as st
import pandas as pd
import numpy as np
import json
from io import BytesIO
from datetime import datetime
import os

SCENARIO_STORE = "scenarios.json"

# -------------------- Scenario Storage --------------------
def load_scenarios():
    if os.path.exists(SCENARIO_STORE):
        try:
            with open(SCENARIO_STORE, "r") as f:
                return json.load(f)
        except:
            return {}
    return {}


def save_scenarios(store):
    with open(SCENARIO_STORE, "w") as f:
        json.dump(store, f, indent=2, default=str)

# -------------------- Productivity Logic --------------------
def generate_productivity_list(years, yoy_list, cum_prod):
    if cum_prod is not None:
        # cumulative productivity applied to all years uniformly
        # Example: cumulative +20% over 5 years means yearly multiplier = (1.20)^(1/years)
        total_multiplier = 1 + cum_prod / 100
        annual_multiplier = total_multiplier ** (1 / years)
        yoy = [(annual_multiplier - 1) * 100] * years
        return yoy

    # else use manual YoY list
    return yoy_list


def cumulative_multiplier(prod_list):
    multipliers = []
    running = 1
    for p in prod_list:
        running *= (1 + p / 100)
        multipliers.append(running)
    return multipliers

# -------------------- Projection Engine --------------------
def compute_projection(base_fte, on_fte, off_fte, near_fte, base_year, years, prod_list, pyramid):
    prod_cum = cumulative_multiplier(prod_list)
    years_list = [base_year + i for i in range(years)]

    rows = []
    for i, year in enumerate(years_list):
        multiplier = prod_cum[i]
        required_total = base_fte / multiplier

        # Split FTE based on initial proportions
        total_original = on_fte + off_fte + near_fte
        on_new = required_total * (on_fte / total_original)
        off_new = required_total * (off_fte / total_original)
        near_new = required_total * (near_fte / total_original)

        rows.append({
            "Year": year,
            "Total_FTE": round(required_total, 3),
            "Onshore_FTE": round(on_new, 3),
            "Offshore_FTE": round(off_new, 3),
            "Nearshore_FTE": round(near_new, 3),
            "Productivity_Multiplier": round(multiplier, 3)
        })

    return pd.DataFrame(rows)

# -------------------- Excel Export --------------------
def create_excel(inputs, projection, scenarios):
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame([inputs]).transpose().to_excel(writer, sheet_name="Inputs", header=False)
        projection.to_excel(writer, sheet_name="Projection", index=False)
        if scenarios:
            recs = []
            for k, v in scenarios.items():
                recs.append({"Scenario": k, "Saved": v.get("saved_at"), **v.get("summary", {})})
            pd.DataFrame(recs).to_excel(writer, sheet_name="Saved_Scenarios", index=False)
        writer.save()
    buffer.seek(0)
    return buffer.getvalue()

# -------------------- Streamlit App --------------------
st.set_page_config(page_title="Staffing Scenario Engine", layout="wide")
st.title("Staffing Scenario Engine — Updated Version")

col1, col2 = st.columns([2,1])

# -------------------- Input Panel --------------------
with col1:
    st.header("Inputs")
    base_year = st.number_input("Base Year", min_value=2000, max_value=2100, value=datetime.now().year)
    years = st.selectbox("Projection Horizon (Years)", options=list(range(1,10)), index=4)

    st.markdown("### Productivity Options")
    prod_mode = st.radio("Choose Productivity Input Mode", ["Year-on-Year", "Cumulative Productivity"])

    yoy_list = []
    cum_prod = None

    if prod_mode == "Year-on-Year":
        st.write("Enter % productivity improvement for each year")
        cols = st.columns(years)
        for i in range(years):
            yoy_list.append(cols[i].number_input(f"Y{i+1}", value=0.0, format="%.2f"))
    else:
        cum_prod = st.number_input("Cumulative Productivity % over project horizon", value=0.0, format="%.2f")

    st.markdown("---")
    st.subheader("FTE Inputs")
    base_fte = st.number_input("Total Base FTE", min_value=0.0, value=10.0)
    on_fte = st.number_input("Onshore FTE", min_value=0.0, value=3.0)
    off_fte = st.number_input("Offshore FTE", min_value=0.0, value=5.0)
    near_fte = st.number_input("Nearshore FTE", min_value=0.0, value=2.0)

    st.markdown("---")
    st.subheader("Pyramid Data (JSON Format)")
    pyramid_text = st.text_area("Pyramid JSON", value='{"Lead": {"Senior":3, "Junior":6}}')
    try:
        pyramid = json.loads(pyramid_text)
    except:
        st.error("Invalid JSON. Using empty pyramid.")
        pyramid = {}

    scenario_name = st.text_input("Scenario Name", value=f"Scenario_{datetime.now().strftime('%Y%m%d_%H%M')}" )
    notes = st.text_area("Notes")

    run_button = st.button("Run Scenario")

# -------------------- Saved Scenarios Panel --------------------
with col2:
    st.header("Saved Scenarios")
    scenarios = load_scenarios()

    if scenarios:
        selected = st.selectbox("Select Scenario", [None] + list(scenarios.keys()))
        if selected:
            st.subheader(selected)
            st.json(scenarios[selected])

# -------------------- Run Scenario --------------------
if run_button:
    prod_list = generate_productivity_list(years, yoy_list, cum_prod)
    projection_df = compute_projection(base_fte, on_fte, off_fte, near_fte, base_year, years, prod_list, pyramid)

    st.success("Scenario Successfully Generated")
    st.subheader("Projection Table")
    st.dataframe(projection_df)

    # Summary
    summary = {
        "Total_FTE_Year1": float(projection_df.iloc[0]["Total_FTE"]),
        "Total_FTE_LastYear": float(projection_df.iloc[-1]["Total_FTE"])
    }

    # Save Scenario
    scenarios = load_scenarios()
    scenarios[scenario_name] = {
        "saved_at": datetime.now().isoformat(),
        "notes": notes,
        "inputs": {
            "base_year": base_year,
            "years": years,
            "productivity": prod_list,
            "base_fte": base_fte,
            "on_fte": on_fte,
            "off_fte": off_fte,
            "near_fte": near_fte,
            "pyramid": pyramid
        },
        "summary": summary
    }
    save_scenarios(scenarios)

    st.success(f"Scenario '{scenario_name}' saved")

    # Excel download
    excel_bytes = create_excel(scenarios[scenario_name]["inputs"], projection_df, scenarios)
    st.download_button("Download Excel", data=excel_bytes, file_name=f"{scenario_name}.xlsx")
