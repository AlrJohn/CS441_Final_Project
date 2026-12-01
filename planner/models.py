"""Store the shelter inputs and the results used by the app."""

from dataclasses import dataclass, field


@dataclass
class User:
    """A device with a location, required Mbps, and a critical-service flag."""

    user_id: str
    x: float
    y: float
    critical: bool
    demand_mbps: float


@dataclass
class PowerSetting:
    """One AP setting: its electrical watts, capacity, and reachable devices."""

    electrical_watts: float
    capacity_mbps: float
    covered_user_ids: set[str]


@dataclass
class AccessPoint:
    """An installed AP with named settings such as low, medium, and high."""

    ap_id: str
    x: float
    y: float
    highest_setting: str
    settings: dict[str, PowerSetting]


@dataclass
class Scenario:
    """The devices and APs shared by both algorithms in one shelter."""

    scenario_id: str
    description: str
    interval_hours: float  # The period used to calculate normal energy in Wh.
    users: list[User]
    access_points: list[AccessPoint]


@dataclass
class ServiceResult:
    """Show which required devices connected and which remain unserved."""

    assignments: dict[str, str]
    unserved_user_ids: list[str]
    complete: bool


@dataclass
class SearchStep:
    """Keep the current and best costs for the search-progress graph."""

    step: int
    current_value: float
    best_value: float | None


@dataclass
class PlanResult:
    """Return an AP configuration with its service, power, and search progress."""

    configuration: dict[str, str]
    service: ServiceResult
    power_watts: float
    steps: int = 0
    history: list[SearchStep] = field(default_factory=list)  # Give each result its own history.


@dataclass
class AnnealingSettings:
    """Control how long annealing searches and how quickly it cools."""

    max_steps: int = 300  # The normal demonstration allows 300 proposed changes.
    seed: int = 441  # Repeat a search with the same random choices.
    initial_temperature: float = 5.0  # Allow some higher-cost choices early on.
    minimum_temperature: float = 0.01  # Stop if the search cools below this value.
    cooling_rate: float = 0.99  # Keep 99% of the temperature after each proposal.
