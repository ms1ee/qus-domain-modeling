"""System-level state management: funds, rider pool, tick loop and persistence."""

import json
import logging

import globalvar
from order_model import validate_coordinate  # noqa: F401  (re-exported helper)
from path_planner import MAP_SIZE
from rider import DEFAULT_SPEED, IDLE, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500

DEFAULT_CONFIG = {
    "recruit_fund_threshold": RECRUIT_FUND_THRESHOLD,
    "recruit_cost": RECRUIT_COST,
    "rider_speed": DEFAULT_SPEED,
}

CONFIGURABLE_KEYS = {"funds", "recruit_fund_threshold", "recruit_cost", "rider_speed"}


def init_system():
    """Initialise the global variables with default system parameters.

    Sets funds to 1000, an empty rider list, rider id counter to 0, the
    running flag to True, tick to 0, and an empty order list.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("config", dict(DEFAULT_CONFIG))
    logger.info("System initialised with funds=%s", INITIAL_FUNDS)


class SystemManager:
    """Manages funds, riders, the simulation clock and persistence."""

    def __init__(self):
        """Ensure the global store is initialised."""
        if globalvar.get_value("riders") is None:
            init_system()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds")

    @property
    def riders(self):
        """The live list of riders."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _config(self, key):
        return globalvar.get_value("config")[key]

    def _add_funds(self, delta):
        globalvar.set_value("funds", self.funds + delta)

    def idle_riders(self):
        """Return riders whose state is IDLE."""
        return [r for r in self.riders if r.state == IDLE]

    def is_running(self):
        """Return the main loop control flag."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Request the main loop to exit."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    # ------------------------------------------------------------------
    # Rider recruitment
    # ------------------------------------------------------------------
    def recruit_rider(self):
        """Create a new rider and deduct the recruitment cost.

        Returns:
            Rider: The newly created rider at (400, 400), status idle.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=self._config("rider_speed"))
        self.riders.append(rider)
        self._add_funds(-self._config("recruit_cost"))
        logger.info("Recruited rider #%s, funds now %s", counter, self.funds)
        return rider

    def maybe_recruit(self, pending_count):
        """Recruit a rider when funds allow and orders outnumber idle riders.

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            Rider | None: The new rider, or None when no recruitment happened.
        """
        if self.funds < self._config("recruit_fund_threshold"):
            return None
        if pending_count <= len(self.idle_riders()):
            return None
        return self.recruit_rider()

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Every rider moves once. Status-change log entries produced during the
        tick are returned so the caller can report them.

        Returns:
            list[dict]: New rider log entries written during this tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        snapshot = [(rider, len(rider.log)) for rider in self.riders]
        for rider in list(self.riders):
            rider.move()
        events = []
        for rider, start_index in snapshot:
            events.extend(rider.log[start_index:])
        return events

    # ------------------------------------------------------------------
    # Consistency and recovery
    # ------------------------------------------------------------------
    def check_consistency(self):
        """Check system invariants and repair recoverable problems.

        Returns:
            list[str]: Descriptions of problems found (empty when healthy).
        """
        problems = []
        riders = self.riders
        ids = [r.rider_id for r in riders]
        if len(set(ids)) != len(ids):
            problems.append("duplicate rider ids detected")
        counter = globalvar.get_value("rider_id_counter", 0)
        if ids and max(ids) > counter:
            problems.append("rider id counter behind existing ids")
            globalvar.set_value("rider_id_counter", max(ids))
        if not isinstance(self.funds, int):
            problems.append("funds is not an integer")
            globalvar.set_value("funds", 0)

        for rider in riders:
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                problems.append(f"rider #{rider.rider_id} outside map")
                rider.x = min(max(rider.x, 0), MAP_SIZE)
                rider.y = min(max(rider.y, 0), MAP_SIZE)
            if rider.state == IDLE and rider.current_order is not None:
                problems.append(f"rider #{rider.rider_id} idle with active order")
                rider.current_order = None
                rider.path = []
            if rider.state != IDLE and rider.current_order is None:
                problems.append(f"rider #{rider.rider_id} busy without order")
                rider.state = IDLE
                rider.path = []
                rider.start_next_order()
        for problem in problems:
            logger.warning("Consistency check: %s", problem)
        return problems

    # ------------------------------------------------------------------
    # Configuration and persistence
    # ------------------------------------------------------------------
    def load_config(self, path):
        """Load system parameters from a JSON configuration file.

        Supported keys: funds, recruit_fund_threshold, recruit_cost, rider_speed.

        Args:
            path: Path to the JSON file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the JSON is invalid or contains bad values.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid configuration file: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        for key, value in data.items():
            if key not in CONFIGURABLE_KEYS:
                logger.warning("Ignoring unknown configuration key '%s'", key)
                continue
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"configuration value for '{key}' must be an integer")
            if key == "funds":
                globalvar.set_value("funds", value)
            else:
                globalvar.get_value("config")[key] = value
        logger.info("Configuration loaded from %s", path)

    def save_state(self, path):
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "tick": self.tick_count,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "config": dict(globalvar.get_value("config")),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("System state saved to %s", path)
