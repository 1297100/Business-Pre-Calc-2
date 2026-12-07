import json
import math
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Career Venture Lab | ROB-2 Robotics Studio",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# HELPER FUNCTIONS & EXACT MONEY ARITHMETIC
# ---------------------------------------------------------------------------
def d(val) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fmt_usd(val) -> str:
    return f"${d(val):,.2f}"


def get_default_state() -> dict:
    return {
        "team_id": "TEAM-ROB2",
        "course": "Precalculus",
        "pathway_id": "ROB-2",
        "business_name": "Robotics Kit and Repair Studio",
        "selected_level": "Foundation",
        "teacher_approved_skills": "Rational average cost, function composition, domain & asymptotes",
        "snapshot_id": "SNAP-0001",
        "state_version": 1,
        "simulation_date": "2027-01-31",
        "base_period": "Monthly",
        "working_days": 22,
        "currency": "USD",
        "random_seed": 2027,
        "processed_run_ids": [],
        "assumptions": [
            "All figures are fictional teaching defaults from ROB-2 handbook.",
            "Components are expensed when attempted/consumed; cash outflow occurs upon restock.",
            "Non-component variable expenses ($35/unit) are paid in cash per attempted unit.",
            "Borrowing, interest, refunds, depreciation, and sales tax are disabled at baseline.",
        ],
        "sources": [
            "Career Venture Lab Student Handbook (November 2026), Pathway ROB-2 & ROB Package (pp. 26, 69, 78-82)"
        ],
        "parameters": {
            "base_price": 120.00,
            "D0": 40,
            "staff_hours": 90.0,
            "hours_per_unit": 3.0,
            "defect_rate": 0.0,
            "component_unit_cost": 30.00,
            "non_component_var_cost": 35.00,  # assembly $20 + packaging $10 + warranty $5
            "fixed_cost_monthly": 600.00,     # workspace $250 + software $100 + maint $150 + admin $100
        },
        "balances": {
            "owner_contribution": 12000.00,
            "equipment_assets": 4000.00,
            "pre_opening_expense": 0.00,
            "opening_cash": 5000.00,
            "cash": 5000.00,
            "opening_stock_units": 100,
            "stock_units": 100,
            "inventory_value": 3000.00,
            "debt": 0.00,
            "retained_earnings": 0.00,
        },
        "cost_lines": {
            "variable_per_attempted_unit": {
                "components_COGS": 30.00,
                "assembly_labor": 20.00,
                "packaging": 10.00,
                "warranty_consumables": 5.00,
            },
            "monthly_fixed": {
                "workspace": 250.00,
                "software": 100.00,
                "equipment_maintenance": 150.00,
                "admin": 100.00,
            },
        },
        "offerings": [
            {
                "offering_id": "OFF-KIT-01",
                "name": "Introductory robot kit (Primary)",
                "unit": "kit",
                "price": 120.00,
                "demand_rule": "q(p) = max(0, 80 - (1/3)*p)",
                "capacity_rule": "min(floor(staff_hours/hours_per_unit), stock_units)",
            }
        ],
        "ledger": [],
        "recommendations": [],
        "campaigns": [],
        "decisions": [],
    }


if "sim_state" not in st.session_state:
    st.session_state.sim_state = get_default_state()

state = st.session_state.sim_state


# ---------------------------------------------------------------------------
# DETERMINISTIC MONTHLY SIMULATION ENGINE (ROB PACKAGE RULES)
# ---------------------------------------------------------------------------
def run_monthly_step(
    sim_state: dict,
    run_id: str,
    sim_date: str,
    requested: int,
    restock_units: int = 0,
    ad_cost: float = 0.0,
    capacity_override: Optional[int] = None,
    mode_label: str = "Normal",
):
    if run_id in sim_state["processed_run_ids"]:
        return False, f"Duplicate run_id '{run_id}' rejected. No new transactions created."

    if requested < 0 or restock_units < 0 or ad_cost < 0:
        return False, "Negative quantities or costs are rejected."

    p = sim_state["parameters"]
    b = sim_state["balances"]

    price = d(p["base_price"])
    comp_unit_cost = d(p["component_unit_cost"])
    non_comp_unit_cost = d(p["non_component_var_cost"])
    fixed_cost = d(p["fixed_cost_monthly"])
    ad_expense = d(ad_cost)
    defect_rate = float(p["defect_rate"])

    # Restock occurs before fulfillment
    restock_cash_outflow = d(restock_units) * comp_unit_cost
    available_stock = int(b["stock_units"]) + int(restock_units)

    if capacity_override is not None:
        capacity = int(capacity_override)
    else:
        capacity = math.floor(float(p["staff_hours"]) / float(p["hours_per_unit"]))

    attempted = min(int(requested), capacity, available_stock)
    failed = math.floor(attempted * defect_rate)
    sold = attempted - failed
    unserved_demand = max(0, int(requested) - attempted)

    revenue = price * d(sold)
    consumed_component_cost = d(attempted) * comp_unit_cost
    non_comp_var_cost = d(attempted) * non_comp_unit_cost
    total_variable_expense = consumed_component_cost + non_comp_var_cost
    total_expense = total_variable_expense + fixed_cost + ad_expense
    operating_profit = revenue - total_expense

    # Cash rule: component cash outflow occurs on restock; non-component variable paid on attempted units
    ending_cash = (
        d(b["cash"])
        + revenue
        - restock_cash_outflow
        - non_comp_var_cost
        - fixed_cost
        - ad_expense
    )

    ending_stock_units = available_stock - attempted
    ending_inventory_val = d(b["inventory_value"]) + restock_cash_outflow - consumed_component_cost
    ending_retained = d(b["retained_earnings"]) + operating_profit

    next_version = sim_state["state_version"] + 1
    tx_base = f"TX-{next_version:04d}"

    new_entries = [
        {
            "transaction_id": f"{tx_base}-SUMMARY",
            "run_id": run_id,
            "date": sim_date,
            "mode": mode_label,
            "event_type": "Monthly Summary",
            "category": "Operations & Finance",
            "requested": int(requested),
            "capacity": int(capacity),
            "attempted": int(attempted),
            "failed": int(failed),
            "sold": int(sold),
            "unserved_demand": int(unserved_demand),
            "revenue": float(revenue),
            "variable_expense": float(total_variable_expense),
            "fixed_expense": float(fixed_cost),
            "marketing_expense": float(ad_expense),
            "total_expense": float(total_expense),
            "operating_profit": float(operating_profit),
            "restock_units": int(restock_units),
            "restock_cash_outflow": float(restock_cash_outflow),
            "closing_cash": float(ending_cash),
            "closing_stock_units": int(ending_stock_units),
            "closing_inventory_value": float(ending_inventory_val),
            "state_version": next_version,
        }
    ]

    sim_state["ledger"].extend(new_entries)
    sim_state["processed_run_ids"].append(run_id)
    sim_state["balances"]["cash"] = float(ending_cash)
    sim_state["balances"]["stock_units"] = int(ending_stock_units)
    sim_state["balances"]["inventory_value"] = float(ending_inventory_val)
    sim_state["balances"]["retained_earnings"] = float(ending_retained)
    sim_state["state_version"] = next_version
    sim_state["simulation_date"] = sim_date
    sim_state["snapshot_id"] = f"SNAP-{next_version:04d}"

    return True, f"Run '{run_id}' committed (State v{next_version}). Sold {sold} kits; Profit: {fmt_usd(operating_profit)}."


# ---------------------------------------------------------------------------
# SIDEBAR: STATE MANAGEMENT, SNAPSHOT EXPORT/IMPORT & CONTROLS
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("ROB-2 Control Panel")
    st.caption("Pathway ROB-2 | Precalculus | Robotics Kit & Repair Studio")

    state["team_id"] = st.text_input("Team ID", value=state["team_id"], key="team_id_input")
    levels = ["Foundation", "Applied", "Advanced"]
    new_level = st.selectbox(
        "Challenge Level (Teacher Approved)",
        levels,
        index=levels.index(state["selected_level"]),
        key="challenge_level_select",
    )
    if new_level != state["selected_level"]:
        state["selected_level"] = new_level
        st.info(f"Challenge Level switched to **{new_level}**. Task, equations, and visuals updated.")

    st.divider()
    st.subheader("State & Snapshot (JSON)")
    st.write(f"**Snapshot ID:** `{state['snapshot_id']}`")
    st.write(f"**State Version:** `v{state['state_version']}`")
    st.write(f"**Current Date:** `{state['simulation_date']}`")

    snapshot_json = json.dumps(state, indent=2)
    st.download_button(
        label="Save / Export Snapshot JSON",
        data=snapshot_json,
        file_name=f"{state['team_id']}_ROB2_v{state['state_version']}.json",
        mime="application/json",
        key="download_snapshot_json",
    )

    uploaded_file = st.file_uploader("Restore Snapshot JSON", type=["json"], key="upload_snapshot_json")
    if uploaded_file is not None:
        try:
            loaded = json.load(uploaded_file)
            if loaded.get("team_id") != state["team_id"]:
                st.error(
                    f"Import Rejected: Snapshot team_id '{loaded.get('team_id')}' does not match active team '{state['team_id']}'."
                )
            elif loaded.get("pathway_id") != "ROB-2":
                st.error("Import Rejected: Snapshot pathway_id must be ROB-2.")
            elif int(loaded.get("state_version", 0)) < state["state_version"]:
                st.error(
                    f"Stale Version Rejected: Imported v{loaded.get('state_version')} is older than current v{state['state_version']}."
                )
            else:
                st.session_state.sim_state = loaded
                st.success(f"Snapshot v{loaded['state_version']} restored successfully.")
                st.rerun()
        except Exception as exc:
            st.error(f"Invalid JSON file: {exc}")

    if st.button("Reset to Opening Baseline ($5,000 Cash, 100 Kits)", key="reset_baseline_btn"):
        current_team = state["team_id"]
        current_lvl = state["selected_level"]
        st.session_state.sim_state = get_default_state()
        st.session_state.sim_state["team_id"] = current_team
        st.session_state.sim_state["selected_level"] = current_lvl
        st.rerun()


# ---------------------------------------------------------------------------
# MAIN NAVIGATION TABS (STAGE 1 CORE + CLEARLY MARKED STAGE 2/3 PLACEHOLDERS)
# ---------------------------------------------------------------------------
tab_overview, tab_inputs, tab_math, tab_tests, tab_stage2 = st.tabs(
    [
        "1. Overview & Ledger",
        "2. Inputs & Simulation Run",
        "3. Precalculus Math Panel",
        "4. Fixture & Acceptance Tests",
        "5. Stage 2-4 Modules (Roadmap)",
    ]
)

# ---------------------------------------------------------------------------
# TAB 1: OVERVIEW & DATED EVENT LEDGER
# ---------------------------------------------------------------------------
with tab_overview:
    st.header("Robotics Kit and Repair Studio — Overview")
    st.info(
        "Simulation Notice: All businesses, customers, transactions, and funds are fictional teaching assumptions."
    )

    b = state["balances"]
    p = state["parameters"]
    derived_cap = math.floor(float(p["staff_hours"]) / float(p["hours_per_unit"]))

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Spendable Cash", fmt_usd(b["cash"]))
    col2.metric("Component Stock", f"{b['stock_units']} kits ({fmt_usd(b['inventory_value'])})")
    col3.metric("Monthly Staff Capacity", f"{derived_cap} kits/mo")
    col4.metric("Retained Earnings", fmt_usd(b["retained_earnings"]))

    st.subheader("Simplified Balance Sheet Check (Assets = Liabilities + Equity)")
    total_assets = d(b["cash"]) + d(b["inventory_value"]) + d(b["equipment_assets"])
    total_liab_eq = d(b["debt"]) + d(b["owner_contribution"]) + d(b["retained_earnings"])
    c_a, c_b, c_c = st.columns(3)
    c_a.write(f"**Total Assets:** {fmt_usd(total_assets)} (Cash + Inventory + $4,000 Equipment)")
    c_b.write(f"**Liabilities + Equity:** {fmt_usd(total_liab_eq)} (Debt + $12,000 Owner + Retained Earnings)")
    c_c.write(f"**Reconciled:** {'PASS' if total_assets == total_liab_eq else 'CHECK'}")

    st.subheader("Dated Event Ledger (Actual Simulated Transactions)")
    if state["ledger"]:
        df_ledger = pd.DataFrame(state["ledger"])
        st.dataframe(df_ledger, use_container_width=True)
        csv_data = df_ledger.to_csv(index=False)
        st.download_button(
            label="Export Ledger CSV",
            data=csv_data,
            file_name=f"{state['team_id']}_ROB2_ledger_v{state['state_version']}.csv",
            mime="text/csv",
            key="download_ledger_csv",
        )
    else:
        st.write("No monthly simulation runs committed yet. Use **Tab 2** or run the **Monthly Fixture** in **Tab 4**.")

# ---------------------------------------------------------------------------
# TAB 2: INPUTS, PARAMETERS & SINGLE-STEP SIMULATION RUN
# ---------------------------------------------------------------------------
with tab_inputs:
    st.header("Business Parameters & Monthly Operating Step")

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader("Editable Operating Parameters")
        new_price = st.number_input("Unit Price ($/kit)", min_value=1.0, value=float(p["base_price"]), step=5.0, key="in_price")
        new_d0 = st.number_input("Baseline Monthly Demand D0 (kits)", min_value=0, value=int(p["D0"]), step=1, key="in_d0")
        new_hours = st.number_input("Staff Hours / Month", min_value=0.0, value=float(p["staff_hours"]), step=3.0, key="in_hours")
        new_hpu = st.number_input("Assembly Hours / Kit", min_value=0.1, value=float(p["hours_per_unit"]), step=0.5, key="in_hpu")
        new_defect = st.slider("Defect Rate (0.00 to 1.00)", min_value=0.0, max_value=1.0, value=float(p["defect_rate"]), step=0.01, key="in_defect")

        if st.button("Save Parameter Changes", key="save_params_btn"):
            state["parameters"]["base_price"] = new_price
            state["parameters"]["D0"] = int(new_d0)
            state["parameters"]["staff_hours"] = new_hours
            state["parameters"]["hours_per_unit"] = new_hpu
            state["parameters"]["defect_rate"] = new_defect
            st.success("Parameters updated for future calculations and runs.")
            st.rerun()

    with col_right:
        st.subheader("Advance Simulation (One Monthly Step)")
        st.caption("Each step requires a unique Run ID. Duplicate clicks or reruns are automatically blocked.")
        default_run_id = f"RUN-{state['state_version']:03d}"
        run_id_input = st.text_input("Unique Run ID", value=default_run_id, key="in_run_id")
        sim_date_input = st.text_input("Period End Date (YYYY-MM-DD)", value="2027-01-31", key="in_sim_date")
        req_units = st.number_input("Requested Kits This Month", min_value=0, value=int(p["D0"]), step=1, key="in_req_units")
        restock_qty = st.number_input("Component Restock Units Purchased ($30/set)", min_value=0, value=0, step=5, key="in_restock")
        ad_spend = st.number_input("Approved Own-Business Marketing Expense ($)", min_value=0.0, value=0.0, step=25.0, key="in_ad_spend")

        if st.button("Approve & Advance Simulation Once", type="primary", key="advance_sim_btn"):
            ok, msg = run_monthly_step(
                sim_state=state,
                run_id=run_id_input.strip(),
                sim_date=sim_date_input.strip(),
                requested=int(req_units),
                restock_units=int(restock_qty),
                ad_cost=float(ad_spend),
                capacity_override=None,
                mode_label="Normal",
            )
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

# ---------------------------------------------------------------------------
# TAB 3: PRECALCULUS MATH SKILLS & CHALLENGE LEVEL PANEL
# ---------------------------------------------------------------------------
with tab_math:
    st.header(f"Precalculus Math Skills Panel — {state['selected_level']} Level")

    p0 = float(p["base_price"])
    D0 = float(p["D0"])
    F = float(p["fixed_cost_monthly"])
    v = float(p["component_unit_cost"]) + float(p["non_component_var_cost"])
    cap = math.floor(float(p["staff_hours"]) / float(p["hours_per_unit"]))

    st.markdown(
        f"""
        - **Course:** Precalculus | **Pathway:** ROB-2 | **Active Level:** `{state['selected_level']}`
        - **Approved Skills:** {state['teacher_approved_skills']}
        - **Current Parameters:** $p_0 = \\${p0:.2f}$/kit, $D_0 = {int(D0)}$ kits/mo, Fixed $F = \\${F:.2f}$/mo, Variable $v = \\${v:.2f}$/kit, Capacity $= {cap}$ kits/mo
        """
    )

    if state["selected_level"] == "Foundation":
        st.subheader("Foundation Task: Average Cost Rational Function & Asymptotes")
        st.latex(r"C(s) = F + v \cdot s \quad \text{and} \quad A(s) = \frac{C(s)}{s} = \frac{F}{s} + v \quad \text{for } 0 < s \le \text{capacity}")
        st.warning(f"Practical Domain Warning: 0 < s <= {cap} kits. At s = 0, A(0) is UNDEFINED (vertical asymptote at s = 0). Horizontal asymptote: y = {v:.2f} ($/kit).")

        max_s = max(cap, 1)
        s_vals = list(range(1, max_s + 1))
        c_vals = [F + v * s for s in s_vals]
        a_vals = [round(c / s, 2) for c, s in zip(c_vals, s_vals)]

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=s_vals, y=a_vals, mode="lines+markers", name="Average Cost A(s) ($/kit)"))
        fig.add_hline(y=v, line_dash="dash", line_color="orange", annotation_text=f"Horizontal Asymptote y = ${v:.2f}")
        fig.add_vline(x=0, line_dash="dot", line_color="red", annotation_text="Vertical Asymptote s = 0 (Undefined)")
        fig.update_layout(
            title="Average Cost per Kit A(s) on Practical Domain (Continuous View)",
            xaxis_title="Completed Units s (kits/month)",
            yaxis_title="Average Cost ($/kit)",
        )
        st.plotly_chart(fig, use_container_width=True)

        df_math = pd.DataFrame({"Units (s)": s_vals, "Total Cost C(s) ($)": c_vals, "Average Cost A(s) ($/kit)": a_vals})
        st.dataframe(df_math, use_container_width=True)
        st.info("Interpretation Prompt: Why is s = 0 excluded from the domain, and what happens to average cost per kit as production approaches capacity?")

    elif state["selected_level"] == "Applied":
        st.subheader("Applied Task: Composed Demand, Revenue, Cost & Constrained Profit")
        st.latex(r"q(p) = \max\left(0, 2D_0 - \frac{D_0}{p_0}p\right), \quad s(p) = \min(\text{capacity}, q(p)), \quad R(p) = p \cdot s(p), \quad P(p) = R(p) - (F + v \cdot s(p))")

        breakpoint_p = p0 * (2.0 - (cap / D0)) if D0 > 0 else 0.0
        st.write(f"**Capacity Breakpoint Price:** $p = \\${breakpoint_p:.2f}$ (for prices below ${breakpoint_p:.2f}, demand exceeds capacity of {cap} kits).")

        p_max = 2.0 * p0
        steps = 200
        p_grid = [p_max * i / steps for i in range(steps + 1)]
        q_grid = [max(0.0, 2.0 * D0 - (D0 / p0) * pv) for pv in p_grid]
        s_grid = [min(float(cap), qv) for qv in q_grid]
        r_grid = [pv * sv for pv, sv in zip(p_grid, s_grid)]
        c_grid = [F + v * sv for sv in s_grid]
        prof_grid = [rv - cv for rv, cv in zip(r_grid, c_grid)]

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=p_grid, y=r_grid, mode="lines", name="Revenue R(p) ($)"))
        fig.add_trace(go.Scatter(x=p_grid, y=c_grid, mode="lines", name="Total Cost C(s(p)) ($)"))
        fig.add_trace(go.Scatter(x=p_grid, y=prof_grid, mode="lines", name="Profit P(p) ($)"))
        fig.add_hline(y=0, line_dash="dash", line_color="gray", annotation_text="Zero Profit Line ($0)")
        fig.add_vline(x=breakpoint_p, line_dash="dot", line_color="purple", annotation_text=f"Capacity Breakpoint p=${breakpoint_p:.2f}")
        fig.update_layout(
            title="Composed Revenue, Cost, and Constrained Profit vs. Price (Continuous Projection)",
            xaxis_title="Unit Price p ($/kit)",
            yaxis_title="Monthly Dollars ($)",
        )
        st.plotly_chart(fig, use_container_width=True)

        test_prices = [round(breakpoint_p, 2), round(p0, 2), round(p0 * 1.25, 2)]
        rows = []
        for tp in test_prices:
            q_cont = max(0.0, 2.0 * D0 - (D0 / p0) * tp)
            s_cont = min(float(cap), q_cont)
            s_int = min(cap, math.floor(q_cont))
            rows.append(
                {
                    "Price p ($)": tp,
                    "Continuous Demand q(p)": round(q_cont, 2),
                    "Constrained Continuous s(p)": round(s_cont, 2),
                    "Integer Transaction Units": s_int,
                    "Continuous Profit ($)": round(tp * s_cont - (F + v * s_cont), 2),
                    "Integer Transaction Profit ($)": round(tp * s_int - (F + v * s_int), 2),
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
        st.info("Interpretation Prompt: How does the capacity constraint change the formula for R(p) when p < breakpoint, and why does continuous profit differ from integer ledger transactions?")

    else:
        st.subheader("Advanced Task: Seasonal Trigonometric Demand Extension (12-Month Period)")
        st.latex(r"D(t) = D_0 \left(1 + 0.20 \sin\left(\frac{2\pi(t - 1)}{12}\right)\right), \quad s(t) = \min(\text{capacity}, D(t))")
        st.caption("Assumed fictional seasonality (unlocked after trigonometry instruction). Peak at month t = 4 (1.2*D0); minimum at month t = 10 (0.8*D0).")

        months = list(range(1, 13))
        d_t = [D0 * (1.0 + 0.20 * math.sin(2.0 * math.pi * (t - 1) / 12.0)) for t in months]
        s_t = [min(float(cap), dv) for dv in d_t]

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=months, y=d_t, mode="lines+markers", name="Modeled Seasonal Demand D(t)"))
        fig.add_trace(go.Scatter(x=months, y=s_t, mode="lines+markers", name="Capacity-Clipped Sales s(t)"))
        fig.add_hline(y=cap, line_dash="dash", line_color="red", annotation_text=f"Capacity Ceiling ({cap} kits)")
        fig.update_layout(
            title="12-Month Seasonal Demand vs. Realized Sales (Projected Scenario)",
            xaxis_title="Month Index t (1 to 12)",
            yaxis_title="Kits / Month",
        )
        st.plotly_chart(fig, use_container_width=True)

        df_season = pd.DataFrame(
            {
                "Month (t)": months,
                "Modeled Demand D(t)": [round(dv, 2) for dv in d_t],
                "Clipped Sales s(t)": [round(sv, 2) for sv in s_t],
                "Unserved Demand": [round(max(0.0, dv - sv), 2) for dv, sv in zip(d_t, s_t)],
            }
        )
        st.dataframe(df_season, use_container_width=True)
        st.info("Interpretation Prompt: At t = 4 and t = 10, how does the capacity ceiling affect realized sales, and why would extrapolating this sine wave beyond 12 months without checking capacity be risky?")

# ---------------------------------------------------------------------------
# TAB 4: FIXTURE MODE & HANDBOOK ACCEPTANCE TESTS
# ---------------------------------------------------------------------------
with tab_tests:
    st.header("ROB Package Fixture & Acceptance Tests")
    st.warning(
        "Fixture Mode Warning: Replaying monthly_fixture.csv uses explicit capacity_override values to verify ledger math. Reset state before running."
    )

    fixture_rows = [
        {"month": "2027-01-31", "requested": 40, "capacity_override": 30, "ad_cost": 0, "exp_sold": 30, "exp_rev": 3600.0, "exp_exp": 2550.0, "exp_prof": 1050.0, "exp_cash": 6950.0, "exp_stock": 70},
        {"month": "2027-02-28", "requested": 44, "capacity_override": 30, "ad_cost": 100, "exp_sold": 30, "exp_rev": 3600.0, "exp_exp": 2650.0, "exp_prof": 950.0, "exp_cash": 8800.0, "exp_stock": 40},
        {"month": "2027-03-31", "requested": 36, "capacity_override": 22, "ad_cost": 0, "exp_sold": 22, "exp_rev": 2640.0, "exp_exp": 2030.0, "exp_prof": 610.0, "exp_cash": 10070.0, "exp_stock": 18},
    ]
    st.subheader("1. Three-Month Fixture Replay (monthly_fixture.csv)")
    st.dataframe(pd.DataFrame(fixture_rows), use_container_width=True)

    if st.button("Reset & Execute 3-Month Fixture Test", key="run_fixture_btn"):
        current_team = state["team_id"]
        current_lvl = state["selected_level"]
        test_state = get_default_state()
        test_state["team_id"] = current_team
        test_state["selected_level"] = current_lvl

        results = []
        for idx, row in enumerate(fixture_rows, start=1):
            run_monthly_step(
                sim_state=test_state,
                run_id=f"FIXTURE-M{idx}",
                sim_date=row["month"],
                requested=row["requested"],
                restock_units=0,
                ad_cost=row["ad_cost"],
                capacity_override=row["capacity_override"],
                mode_label="Fixture Override",
            )
            entry = test_state["ledger"][-1]
            passed = (
                entry["sold"] == row["exp_sold"]
                and abs(entry["revenue"] - row["exp_rev"]) < 0.01
                and abs(entry["total_expense"] - row["exp_exp"]) < 0.01
                and abs(entry["operating_profit"] - row["exp_prof"]) < 0.01
                and abs(entry["closing_cash"] - row["exp_cash"]) < 0.01
                and entry["closing_stock_units"] == row["exp_stock"]
            )
            results.append(
                {
                    "Month": row["month"],
                    "Actual Sold": entry["sold"],
                    "Actual Revenue": entry["revenue"],
                    "Actual Expense": entry["total_expense"],
                    "Actual Profit": entry["operating_profit"],
                    "Actual Cash": entry["closing_cash"],
                    "Actual Stock": entry["closing_stock_units"],
                    "Status": "PASS" if passed else "FAIL",
                }
            )
        st.session_state.sim_state = test_state
        st.dataframe(pd.DataFrame(results), use_container_width=True)

    st.subheader("2. Business-Specific Stock & Zero-Sales Checks")
    if st.button("Run Stock=10 & Zero-Sales Unit Tests", key="run_unit_tests_btn"):
        s_a = get_default_state()
        s_a["balances"]["stock_units"] = 10
        s_a["balances"]["inventory_value"] = 300.0
        run_monthly_step(s_a, "TEST-STOCK10", "2027-01-31", requested=10, restock_units=0, ad_cost=0)
        e_a = s_a["ledger"][-1]
        pass_a = (
            e_a["sold"] == 10
            and e_a["revenue"] == 1200.0
            and e_a["total_expense"] == 1250.0
            and e_a["operating_profit"] == -50.0
            and e_a["closing_stock_units"] == 0
        )

        s_b = get_default_state()
        run_monthly_step(s_b, "TEST-ZERO", "2027-01-31", requested=0, restock_units=0, ad_cost=0)
        e_b = s_b["ledger"][-1]
        pass_b = e_b["revenue"] == 0.0 and e_b["variable_expense"] == 0.0 and e_b["operating_profit"] == -600.0

        st.write(f"- **Stock=10 Inventory Consumption Test:** {'PASS' if pass_a else 'FAIL'} (Profit: {fmt_usd(e_a['operating_profit'])}, Closing Stock: {e_a['closing_stock_units']})")
        st.write(f"- **Zero Sales Fixed-Cost Test:** {'PASS' if pass_b else 'FAIL'} (Revenue: {fmt_usd(e_b['revenue'])}, Profit: {fmt_usd(e_b['operating_profit'])})")

# ---------------------------------------------------------------------------
# TAB 5: STAGE 2-4 ROADMAP (UNIMPLEMENTED MODULES MARKED HONESTLY)
# ---------------------------------------------------------------------------
with tab_stage2:
    st.header("Upcoming Build Stages (Not Yet Implemented in Stage 1)")
    st.markdown(
        """
        Per the Career Venture Lab rollout rules, these modules unlock after Stage 1 fixture tests pass and Round 1 is documented:
        - **Stage 2:** Full Report Center (Income Statement, Cash-Flow Report, Budget Variance, PDF Export), Costed Marketing Studio (`campaign_id` duplicate protection), and Manual AI Recommendation Import & Reviewer Approval Workflow.
        - **Stage 3:** Cross-Course Connections Panel (2+ non-math subjects), Frozen Snapshot Practice Assessments, and Required Business Disruption Simulation (15% component cost increase + 1-week delay).
        - **Stage 4 (Optional):** Fictional Demonstration Storefront (`DEMONSTRATION BUSINESS — NO REAL PURCHASES`).
        """
    )
