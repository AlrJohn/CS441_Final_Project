"""Draw the shelter, method comparisons, and search progress."""

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator


AP_COLOR = "#173a59"  # Use navy for working APs in every map.
SERVED_COLOR = "#0c8879"  # Green means the required device is served.
UNSERVED_COLOR = "#d04b46"  # Red marks failed APs and unserved required devices.
GUEST_COLOR = "#aab4bf"  # Guests are outside the critical-only recovery check.
METHOD_COLORS = ["#9aabbc", "#1e5d82", "#0c8879"]  # Reference, greedy, and annealing.


def plot_layout(scenario, result, failed_ap_id=None):
    """Show fixed locations, AP settings, and the connections actually assigned."""
    figure = Figure(figsize=(10, 5.5), layout="constrained")
    axes = figure.subplots()
    access_points = {}

    for access_point in scenario.access_points:
        access_points[access_point.ap_id] = access_point

    # Draw the connection lines first so they stay behind the device markers.
    for user in scenario.users:
        if user.user_id in result.service.assignments:
            ap_id = result.service.assignments[user.user_id]
            access_point = access_points[ap_id]
            axes.plot([user.x, access_point.x], [user.y, access_point.y], color="#9bb8cf", linewidth=1.2, zorder=1)

    for access_point in scenario.access_points:
        failed = access_point.ap_id == failed_ap_id
        marker = "X" if failed else "s"
        color = UNSERVED_COLOR if failed else AP_COLOR
        setting = "failed" if failed else result.configuration[access_point.ap_id]
        label = f"{access_point.ap_id}\n{setting}"
        axes.scatter(access_point.x, access_point.y, marker=marker, s=150, color=color, zorder=3)
        axes.annotate(label, (access_point.x, access_point.y), xytext=(0, -17), textcoords="offset points", ha="center", va="top", fontsize=11, weight="bold", color=color)

    for user in scenario.users:
        color = GUEST_COLOR

        if user.user_id in result.service.assignments:
            color = SERVED_COLOR
        elif failed_ap_id is None or user.critical:
            color = UNSERVED_COLOR

        marker = "*" if user.critical else "o"
        marker_size = 160 if user.critical else 70
        label = f"{user.user_id}\n{user.demand_mbps:g} Mbps"
        axes.scatter(user.x, user.y, marker=marker, s=marker_size, color=color, edgecolors="white", zorder=4)
        axes.annotate(label, (user.x, user.y), xytext=(0, 12), textcoords="offset points", ha="center", va="bottom", fontsize=10.5)

    # The supplied layouts leave room for these fixed label offsets.
    axes.margins(x=0.12, y=0.28)
    axes.set_xlabel("Local x position")
    axes.set_ylabel("Local y position")
    axes.grid(alpha=0.15)
    axes.spines["top"].set_visible(False)
    axes.spines["right"].set_visible(False)

    return figure


def plot_comparison(scenario, runs, recovery=False):
    """Compare energy normally or power after failure, marking incomplete plans."""
    figure = Figure(figsize=(9, 3.5), layout="constrained")
    axes = figure.subplots()
    labels = []

    for index, run in enumerate(runs):
        result = run["result"]
        value = result.power_watts if recovery else result.power_watts * scenario.interval_hours
        required_count = sum(user.critical for user in scenario.users) if recovery else len(scenario.users)
        served_count = len(result.service.assignments)
        labels.append(f"{run['method']}\n{served_count}/{required_count} served")
        bar = axes.bar(index, value, color=METHOD_COLORS[index])
        value_label = f"{value:g}"

        if not result.service.complete:
            bar[0].set_hatch("//")
            bar[0].set_alpha(0.45)
            value_label += " · partial"

        axes.text(index, value, value_label, ha="center", va="bottom", fontsize=11)

    axes.set_xticks(range(len(runs)), labels)
    axes.set_ylabel("Surviving AP power (W)" if recovery else "Normal energy (Wh)")
    axes.margins(y=0.2)
    axes.spines["top"].set_visible(False)
    axes.spines["right"].set_visible(False)

    return figure


def plot_trace(result, unit):
    """Show the current plan and the best complete plan as the search runs."""
    figure = Figure(figsize=(9, 3), layout="constrained")
    axes = figure.subplots()
    steps = []
    current_costs = []
    best_costs = []

    for event in result.history:
        steps.append(event.step)
        current_costs.append(event.current_value)
        best_costs.append(event.best_value)

    # Include final tests that did not lead to another selected greedy change.
    if steps and result.steps > steps[-1]:
        steps.append(result.steps)
        current_costs.append(current_costs[-1])
        best_costs.append(best_costs[-1])

    axes.step(steps, current_costs, where="post", color="#7d9fb9", label="Current plan")
    axes.step(steps, best_costs, where="post", color=SERVED_COLOR, linewidth=2, label="Best complete plan")
    axes.set_xlabel("AP setting changes tested")
    axes.set_ylabel(f"Cost ({unit})")
    axes.xaxis.set_major_locator(MaxNLocator(integer=True))
    axes.grid(alpha=0.15)
    axes.legend()

    return figure
