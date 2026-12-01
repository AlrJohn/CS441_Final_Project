"""Check device connections and calculate power for a fixed AP configuration."""

from .models import PlanResult, ServiceResult


CAPACITY_TOLERANCE = 1e-9  #To be used when comparing floating-point capacity values to avoid precision issues.


def validate_configuration(scenario, configuration, failed_ap_id=None):
    """Require one valid setting for every AP and a known failed AP if supplied."""
    ap_ids = set()

    for access_point in scenario.access_points:
        ap_ids.add(access_point.ap_id)

        if configuration.get(access_point.ap_id) not in access_point.settings:
            raise ValueError(f"Missing or invalid setting for {access_point.ap_id}.")

    if set(configuration) != ap_ids:
        raise ValueError("The configuration must contain exactly the installed APs.")

    if failed_ap_id is not None and failed_ap_id not in ap_ids:
        raise ValueError("The failed AP must be one of the installed APs.")


def calculate_power(scenario, configuration, failed_ap_id=None):
    """Add the functioning APs' electrical watts, excluding the failed AP."""
    validate_configuration(scenario, configuration, failed_ap_id)
    total_watts = 0.0

    for access_point in scenario.access_points:
        if access_point.ap_id != failed_ap_id:
            setting = access_point.settings[configuration[access_point.ap_id]]
            total_watts += setting.electrical_watts

    return total_watts


def assign_users(scenario, configuration, failed_ap_id=None):
    """Use backtracking to connect the largest possible group of required devices.

    Normal service requires every device. After a failure, only critical devices
    are required. Each device must fit entirely on one reachable AP.
    """
    validate_configuration(scenario, configuration, failed_ap_id)
    users_by_id = {}
    required_ids = []

    for user in scenario.users:
        if failed_ap_id is None or user.critical:
            users_by_id[user.user_id] = user
            required_ids.append(user.user_id)

    required_ids.sort()
    reachable_aps = {}
    remaining_capacity = {}

    for user_id in required_ids:
        reachable_aps[user_id] = []

    for access_point in scenario.access_points:
        if access_point.ap_id == failed_ap_id:
            continue

        setting = access_point.settings[configuration[access_point.ap_id]]
        remaining_capacity[access_point.ap_id] = setting.capacity_mbps

        for user_id in required_ids:
            if user_id in setting.covered_user_ids:
                reachable_aps[user_id].append(access_point.ap_id)

    for choices in reachable_aps.values():
        choices.sort()

    current_assignments = {}
    best_assignments = {}

    def backtrack(users_left):
        """Try a connection, check the next device, and undo the trial if needed."""
        nonlocal best_assignments

        if len(current_assignments) > len(best_assignments):
            best_assignments = current_assignments.copy()

        if len(best_assignments) == len(required_ids):
            return

        # Stop a branch if even connecting everyone left cannot improve our best.
        if len(current_assignments) + len(users_left) <= len(best_assignments):
            return

        selected_user_id = None
        selected_choices = []

        # MRV: start with the device that has the fewest legal AP choices.
        for user_id in users_left:
            legal_choices = []
            demand = users_by_id[user_id].demand_mbps

            for ap_id in reachable_aps[user_id]:
                if demand <= remaining_capacity[ap_id] + CAPACITY_TOLERANCE:
                    legal_choices.append(ap_id)

            if selected_user_id is None or len(legal_choices) < len(selected_choices):
                selected_user_id = user_id
                selected_choices = legal_choices

        next_users = users_left.copy()
        next_users.remove(selected_user_id)
        demand = users_by_id[selected_user_id].demand_mbps

        for ap_id in selected_choices:
            original_capacity = remaining_capacity[ap_id]
            remaining_capacity[ap_id] -= demand
            current_assignments[selected_user_id] = ap_id

            backtrack(next_users)

            # Restore the saved capacity so another branch sees the same inputs.
            remaining_capacity[ap_id] = original_capacity
            del current_assignments[selected_user_id]

            if len(best_assignments) == len(required_ids):
                return

        # Skipping one device can make room for more of the remaining devices.
        backtrack(next_users)

    backtrack(required_ids)
    unserved = []

    for user_id in required_ids:
        if user_id not in best_assignments:
            unserved.append(user_id)

    return ServiceResult(best_assignments, unserved, not unserved)


def evaluate_plan(scenario, configuration, failed_ap_id=None):
    """Return the connections and electrical draw for a copied AP configuration."""
    service = assign_users(scenario, configuration, failed_ap_id)
    watts = calculate_power(scenario, configuration, failed_ap_id)

    return PlanResult(configuration.copy(), service, watts)
