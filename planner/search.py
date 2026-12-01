"""Choose normal AP settings and compare greedy and annealing recovery.

Annealing follows Kirkpatrick et al. (1983), doi:10.1126/science.220.4598.671.
Our greedy rules lower normal energy or increase critical service per added watt.
"""

from math import exp, isfinite
from random import Random

from .models import SearchStep
from .simulation import evaluate_plan


def all_high_configuration(scenario):
    """Create a plan with every AP at its highest supplied setting."""
    configuration = {}

    for access_point in scenario.access_points:
        configuration[access_point.ap_id] = access_point.highest_setting

    return configuration


def greedy(scenario):
    """Keep the largest energy-saving change that still serves every device."""
    current = evaluate_plan(scenario, all_high_configuration(scenario))
    current.history = [SearchStep(0, current.power_watts * scenario.interval_hours, current.power_watts * scenario.interval_hours)]
    tested = 0

    while current.service.complete:
        best = current

        for access_point in sorted(scenario.access_points, key=lambda access_point: access_point.ap_id):
            selected = access_point.settings[current.configuration[access_point.ap_id]]

            for setting_name in sorted(access_point.settings):
                if access_point.settings[setting_name].electrical_watts >= selected.electrical_watts:
                    continue

                candidate_configuration = current.configuration.copy()
                candidate_configuration[access_point.ap_id] = setting_name
                candidate = evaluate_plan(scenario, candidate_configuration)
                tested += 1

                if candidate.service.complete and candidate.power_watts < best.power_watts:
                    best = candidate

        if best.power_watts >= current.power_watts:
            break

        # Only selected changes enter greedy's progress graph.
        history = current.history
        cost = best.power_watts * scenario.interval_hours
        history.append(SearchStep(tested, cost, cost))
        current = best
        current.history = history

    current.steps = tested

    return current


def greedy_recovery(scenario, configuration, failed_ap_id):
    """Increase settings by critical devices gained per extra watt until served."""
    if failed_ap_id is None:
        raise ValueError("Select an AP to fail before running recovery.")

    current = evaluate_plan(scenario, configuration, failed_ap_id)
    best_cost = current.power_watts if current.service.complete else None
    current.history = [SearchStep(0, current.power_watts, best_cost)]
    tested = 0

    while not current.service.complete:
        best = None
        best_score = 0.0

        for access_point in sorted(scenario.access_points, key=lambda access_point: access_point.ap_id):
            ap_id = access_point.ap_id

            if ap_id == failed_ap_id:
                continue

            selected = access_point.settings[current.configuration[ap_id]]

            for setting_name in sorted(access_point.settings):
                additional_watts = access_point.settings[setting_name].electrical_watts - selected.electrical_watts

                if additional_watts <= 0:
                    continue

                candidate_configuration = current.configuration.copy()
                candidate_configuration[ap_id] = setting_name
                candidate = evaluate_plan(scenario, candidate_configuration, failed_ap_id)
                additional_devices = len(candidate.service.assignments) - len(current.service.assignments)
                tested += 1

                if additional_devices <= 0:
                    continue

                score = additional_devices / additional_watts

                # Equal scores keep the first choice in the sorted AP order.
                if score > best_score:
                    best = candidate
                    best_score = score

        if best is None:
            break

        history = current.history
        best_cost = best.power_watts if best.service.complete else None
        history.append(SearchStep(tested, best.power_watts, best_cost))
        current = best
        current.history = history

    current.steps = tested

    return current


def _validate_settings(settings):
    """Reject search limits or temperatures that could make the loop invalid."""
    if type(settings.max_steps) is not int or settings.max_steps <= 0:
        raise ValueError("The search limit must be a positive integer.")

    if type(settings.seed) is not int:
        raise ValueError("The random seed must be an integer.")

    for value in [settings.initial_temperature, settings.minimum_temperature, settings.cooling_rate]:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            raise ValueError("Annealing settings must be finite numbers.")

    if not settings.initial_temperature > settings.minimum_temperature > 0:
        raise ValueError("The starting temperature must exceed the positive minimum.")

    if not 0 < settings.cooling_rate < 1:
        raise ValueError("The cooling rate must be between zero and one.")


def _annealing_search(scenario, starting_configuration, allowed_settings, settings, failed_ap_id=None):
    """Search complete plans, keeping the cheapest result separately from current."""
    _validate_settings(settings)
    current = evaluate_plan(scenario, starting_configuration, failed_ap_id)

    if not current.service.complete:
        return current

    # Normal planning compares Wh. Recovery compares W without assuming a duration.
    cost_multiplier = scenario.interval_hours if failed_ap_id is None else 1.0
    best = current
    current_cost = current.power_watts * cost_multiplier
    best_cost = current_cost
    history = [SearchStep(0, current_cost, best_cost)]
    random_generator = Random(settings.seed)
    temperature = settings.initial_temperature
    tested = 0
    eligible_ap_ids = []

    for ap_id in sorted(allowed_settings):
        if len(allowed_settings[ap_id]) > 1:
            eligible_ap_ids.append(ap_id)

    while eligible_ap_ids and tested < settings.max_steps and temperature > settings.minimum_temperature:
        ap_id = random_generator.choice(eligible_ap_ids)
        alternatives = []

        for setting_name in allowed_settings[ap_id]:
            if setting_name != current.configuration[ap_id]:
                alternatives.append(setting_name)

        candidate_configuration = current.configuration.copy()
        candidate_configuration[ap_id] = random_generator.choice(alternatives)
        candidate = evaluate_plan(scenario, candidate_configuration, failed_ap_id)

        # A high temperature may allow extra cost, but never incomplete service.
        if candidate.service.complete:
            candidate_cost = candidate.power_watts * cost_multiplier
            cost_change = candidate_cost - current_cost
            accepted = cost_change <= 0

            if cost_change > 0:
                # Expensive changes become less likely as the temperature falls.
                accepted = random_generator.random() < exp(-cost_change / temperature)

            if accepted:
                current = candidate
                current_cost = candidate_cost

                if current_cost < best_cost:
                    # A later worse current plan must not replace this better one.
                    best = current
                    best_cost = current_cost

        # Rejected proposals still count and cool the search.
        tested += 1
        history.append(SearchStep(tested, current_cost, best_cost))
        temperature *= settings.cooling_rate

    best.steps = tested
    best.history = history

    return best


def simulated_annealing(scenario, settings):
    """Start all-high and search lower-energy plans that serve every device."""
    allowed_settings = {}

    for access_point in scenario.access_points:
        allowed_settings[access_point.ap_id] = sorted(access_point.settings)

    return _annealing_search(scenario, all_high_configuration(scenario), allowed_settings, settings)


def annealing_recovery(scenario, configuration, failed_ap_id, settings):
    """Try unchanged service, then search surviving settings for lower power."""
    _validate_settings(settings)
    unchanged = evaluate_plan(scenario, configuration, failed_ap_id)

    if failed_ap_id is None:
        raise ValueError("Select an AP to fail before running recovery.")

    if unchanged.service.complete:
        return unchanged

    starting_configuration = configuration.copy()
    allowed_settings = {}

    for access_point in scenario.access_points:
        ap_id = access_point.ap_id

        if ap_id == failed_ap_id:
            continue

        original_watts = access_point.settings[configuration[ap_id]].electrical_watts
        allowed_settings[ap_id] = []

        for setting_name in sorted(access_point.settings):
            if access_point.settings[setting_name].electrical_watts >= original_watts:
                allowed_settings[ap_id].append(setting_name)

        starting_configuration[ap_id] = access_point.highest_setting

    result = _annealing_search(scenario, starting_configuration, allowed_settings, settings, failed_ap_id)

    if not result.service.complete and len(result.service.assignments) <= len(unchanged.service.assignments):
        return unchanged

    return result
