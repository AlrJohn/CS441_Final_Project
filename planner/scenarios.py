"""Read the two shelter files and check their coverage, demand, and power values."""

import json
from math import isfinite

from .models import AccessPoint, PowerSetting, Scenario, User


def _check_number(value, name, allow_zero=False):
    """Reject invalid numbers before they reach the search algorithms."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{name} must be a finite number.")

    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{name} must be positive, or zero where allowed.")


def load_scenario(file_path):
    """Read a JSON shelter and return the shared device and AP objects."""
    with open(file_path, encoding="utf-8-sig") as scenario_file:
        data = json.load(scenario_file)

    users = []

    for record in data["users"]:
        user = User(record["user_id"], record["x"], record["y"], record["critical"], record["demand_mbps"])
        users.append(user)

    access_points = []

    for record in data["access_points"]:
        settings = {}

        for name, values in record["settings"].items():
            settings[name] = PowerSetting(values["electrical_watts"], values["capacity_mbps"], set(values["covered_user_ids"]))

        access_point = AccessPoint(record["ap_id"], record["x"], record["y"], record["highest_setting"], settings)
        access_points.append(access_point)

    scenario = Scenario(data["scenario_id"], data["description"], data["interval_hours"], users, access_points)
    validate_scenario(scenario)

    return scenario


def validate_scenario(scenario):
    """Check that IDs, device demands, AP settings, and coverage agree."""
    _check_number(scenario.interval_hours, "Energy interval")

    user_ids = set()

    for user in scenario.users:
        if not user.user_id or user.user_id in user_ids:
            raise ValueError("Device IDs must be nonempty and unique.")

        if type(user.critical) is not bool:
            raise ValueError("A device's critical flag must be true or false.")

        user_ids.add(user.user_id)
        _check_number(user.demand_mbps, "Device demand")

    ap_ids = set()

    for access_point in scenario.access_points:
        if not access_point.ap_id or access_point.ap_id in ap_ids:
            raise ValueError("AP IDs must be nonempty and unique.")

        ap_ids.add(access_point.ap_id)

        if not access_point.settings or access_point.highest_setting not in access_point.settings:
            raise ValueError("Every AP needs settings and a valid highest setting.")

        highest_watts = 0

        for name, setting in access_point.settings.items():
            if not name or name.lower() == "off":
                raise ValueError("Every functioning AP must remain on.")

            _check_number(setting.electrical_watts, "AP watts")
            _check_number(setting.capacity_mbps, "AP capacity", allow_zero=True)

            if not setting.covered_user_ids <= user_ids:
                raise ValueError("AP coverage contains an unknown device ID.")

            highest_watts = max(highest_watts, setting.electrical_watts)

        if access_point.settings[access_point.highest_setting].electrical_watts != highest_watts:
            raise ValueError("The highest setting must have the largest electrical draw.")
