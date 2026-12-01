"""Compare normal Wi-Fi plans, fail one AP, and inspect critical-device recovery."""

import os
from time import perf_counter

import streamlit as st

from planner.models import AnnealingSettings
from planner.scenarios import load_scenario
from planner.search import all_high_configuration, annealing_recovery, greedy, greedy_recovery, simulated_annealing
from planner.simulation import evaluate_plan
from planner.visuals import plot_comparison, plot_layout, plot_trace


PROJECT_FOLDER = os.path.dirname(os.path.abspath(__file__))  # Find data even when launched from another folder.
SCENARIOS = {"Toy shelter": "toy_shelter.json", "Larger shelter": "comparison_shelter.json"}  # The two final comparison cases.


def compare_normal_plans(scenario, settings):
    """Run the reference and both planners with the same normal-service inputs."""
    runs = []

    for method in ["All-high reference", "Greedy", "Simulated annealing"]:
        started = perf_counter()

        if method == "All-high reference":
            result = evaluate_plan(scenario, all_high_configuration(scenario))
        elif method == "Greedy":
            result = greedy(scenario)
        else:
            result = simulated_annealing(scenario, settings)

        runtime_ms = (perf_counter() - started) * 1000
        runs.append({"method": method, "result": result, "runtime_ms": runtime_ms})

    return runs


def compare_recovery(scenario, configuration, failed_ap_id, settings):
    """Give every recovery method the same original plan and failed AP."""
    runs = []

    for method in ["Unchanged settings", "Greedy recovery", "Annealing recovery"]:
        started = perf_counter()

        if method == "Unchanged settings":
            result = evaluate_plan(scenario, configuration, failed_ap_id)
        elif method == "Greedy recovery":
            result = greedy_recovery(scenario, configuration, failed_ap_id)
        else:
            result = annealing_recovery(scenario, configuration, failed_ap_id, settings)

        runtime_ms = (perf_counter() - started) * 1000
        runs.append({"method": method, "result": result, "runtime_ms": runtime_ms})

    return runs


def comparison_rows(scenario, runs, original_configuration=None):
    """Build only the values shown in the comparison table."""
    rows = []
    recovery = original_configuration is not None
    required_count = sum(user.critical for user in scenario.users) if recovery else len(scenario.users)

    for run in runs:
        result = run["result"]
        row = {"Method": run["method"], "Served": f"{len(result.service.assignments)}/{required_count}"}

        if recovery:
            row["Surviving W"] = result.power_watts
            changed_aps = []

            for ap_id in sorted(original_configuration):
                if result.configuration[ap_id] != original_configuration[ap_id]:
                    changed_aps.append(ap_id)

            row["Changed APs"] = ", ".join(changed_aps) or "None"
        else:
            row["Normal Wh"] = result.power_watts * scenario.interval_hours

        row["Changes tested"] = result.steps
        row["Runtime ms"] = round(run["runtime_ms"], 3)
        rows.append(row)

    return rows


def show_plan(scenario, result, failed_ap_id=None):
    """Display the chosen connections and the load on each AP."""
    st.pyplot(plot_layout(scenario, result, failed_ap_id))
    users_by_id = {}

    for user in scenario.users:
        users_by_id[user.user_id] = user

    rows = []

    for access_point in scenario.access_points:
        ap_id = access_point.ap_id
        setting = access_point.settings[result.configuration[ap_id]]
        device_ids = []
        load_mbps = 0.0

        for user_id, assigned_ap in result.service.assignments.items():
            if assigned_ap == ap_id:
                device_ids.append(user_id)
                load_mbps += users_by_id[user_id].demand_mbps

        failed = ap_id == failed_ap_id
        row = {"AP": ap_id, "Setting": "Failed" if failed else result.configuration[ap_id]}
        row["Operating W"] = None if failed else setting.electrical_watts
        row["Assigned Mbps"] = load_mbps
        row["Capacity Mbps"] = None if failed else setting.capacity_mbps
        row["Devices"] = ", ".join(sorted(device_ids))
        rows.append(row)

    st.dataframe(rows, hide_index=True)

    if result.service.unserved_user_ids:
        st.warning("Required devices without service: " + ", ".join(result.service.unserved_user_ids))

    if result.history:
        unit = "W" if failed_ap_id is not None else "Wh"

        with st.expander("Search progress"):
            st.pyplot(plot_trace(result, unit))
            st.caption("Greedy shows the plans it kept. Annealing shows its current and best plans after each tested change.")


def show_inputs(scenario):
    """Show the device demands and the coverage supplied for each AP setting."""
    st.write(scenario.description)
    device_rows = []

    for user in scenario.users:
        device_rows.append({"Device": user.user_id, "Critical": user.critical, "Demand Mbps": user.demand_mbps})

    st.dataframe(device_rows, hide_index=True)
    setting_rows = []

    for access_point in scenario.access_points:
        for name, setting in access_point.settings.items():
            setting_rows.append({"AP": access_point.ap_id, "Setting": name, "Watts": setting.electrical_watts, "Capacity Mbps": setting.capacity_mbps, "Reachable devices": ", ".join(sorted(setting.covered_user_ids))})

    st.dataframe(setting_rows, hide_index=True)
    st.write("All inputs are synthetic. Map positions illustrate connections; the JSON coverage lists determine which devices can reach each AP.")
    st.write("Normal service requires every device. After failure, critical devices are required and guests may lose service. All functioning APs remain on.")


def main():
    """Run normal planning first, then compare recovery for one selected AP."""
    st.set_page_config(page_title="Shelter Wi-Fi Planner", layout="wide")
    st.caption("CS441 · AI group project")
    st.title("Wi-Fi planning and recovery")
    defaults = AnnealingSettings()

    with st.sidebar:
        st.header("Run controls")
        scenario_name = st.selectbox("Shelter scenario", list(SCENARIOS))
        seed = st.number_input("Random seed", min_value=0, value=defaults.seed, step=1)
        # Include short searches for comparison while keeping the demo limit modest.
        max_steps = st.slider("Annealing change limit", min_value=5, max_value=600, value=defaults.max_steps, step=5)

    scenario_path = os.path.join(PROJECT_FOLDER, "data", SCENARIOS[scenario_name])

    try:
        scenario = load_scenario(scenario_path)
    except (OSError, ValueError, KeyError, TypeError) as error:
        st.error(f"Could not load the shelter: {error}")
        return

    settings = AnnealingSettings(max_steps=max_steps, seed=seed)
    input_key = (scenario.scenario_id, seed, max_steps)

    # Results belong to these inputs. Changing a control clears the old results.
    if st.session_state.get("input_key") != input_key:
        st.session_state["input_key"] = input_key
        st.session_state.pop("normal_runs", None)
        st.session_state.pop("recovery_runs", None)

    columns = st.columns(3)
    columns[0].metric("Installed APs", len(scenario.access_points))
    columns[1].metric("Critical devices", sum(user.critical for user in scenario.users))
    columns[2].metric("Total demand (Mbps)", sum(user.demand_mbps for user in scenario.users))
    normal_tab, recovery_tab, inputs_tab = st.tabs(["1 · Normal planning", "2 · Failure & recovery", "3 · Inputs"])
    selected_run = None

    with normal_tab:
        st.subheader("Choose an energy-efficient normal plan")

        if st.button("Run planning comparison", type="primary"):
            st.session_state["normal_runs"] = compare_normal_plans(scenario, settings)
            st.session_state.pop("recovery_runs", None)

        normal_runs = st.session_state.get("normal_runs")

        if normal_runs is None:
            preview = evaluate_plan(scenario, all_high_configuration(scenario))
            st.pyplot(plot_layout(scenario, preview))
            st.caption("Squares: APs. Stars: critical devices. Circles: other devices. Lines show assigned connections.")
        else:
            st.pyplot(plot_comparison(scenario, normal_runs))
            st.dataframe(comparison_rows(scenario, normal_runs), hide_index=True)
            valid_runs = []

            for run in normal_runs:
                if run["result"].service.complete:
                    valid_runs.append(run)

            if not valid_runs:
                st.error("No normal plan serves every device.")
            else:
                names = [run["method"] for run in valid_runs]
                default_index = names.index("Greedy") if "Greedy" in names else 0
                selected_method = st.selectbox("Plan to inspect", names, index=default_index)
                selected_run = valid_runs[names.index(selected_method)]
                show_plan(scenario, selected_run["result"])

    with recovery_tab:
        st.subheader("Simulate one AP failure")

        if selected_run is None:
            st.info("Run normal planning and choose a plan first.")
        else:
            configuration = selected_run["result"].configuration
            st.write(f"Normal plan: **{selected_run['method']}**")
            failed_ap_id = st.selectbox("Failed AP", sorted(configuration))
            recovery_key = (selected_run["method"], failed_ap_id)

            if st.button("Compare recovery methods", type="primary"):
                st.session_state["recovery_runs"] = compare_recovery(scenario, configuration, failed_ap_id, settings)
                st.session_state["recovery_key"] = recovery_key

            recovery_runs = st.session_state.get("recovery_runs")

            if recovery_runs is not None and st.session_state.get("recovery_key") == recovery_key:
                st.pyplot(plot_comparison(scenario, recovery_runs, recovery=True))
                st.dataframe(comparison_rows(scenario, recovery_runs, configuration), hide_index=True)
                names = [run["method"] for run in recovery_runs]
                selected_method = st.radio("Inspect recovery method", names, index=2, horizontal=True)
                result = recovery_runs[names.index(selected_method)]["result"]

                if result.service.complete:
                    st.success("All critical devices are serviceable.")

                show_plan(scenario, result, failed_ap_id)
                st.caption("Gray guests are outside the critical-service check, rather than proven unreachable.")

    with inputs_tab:
        show_inputs(scenario)


if __name__ == "__main__":
    main()
