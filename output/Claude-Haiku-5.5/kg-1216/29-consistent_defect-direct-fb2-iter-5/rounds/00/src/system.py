"""System manager: funds, rider recruitment, simulated time and persistence."""

import json
import logging

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 500


class SystemManager:
    """Core manager for funds, riders and the simulation loop.

    Funds, riders, the rider ID counter, the running flag and the tick
    counter are stored in :mod:`globalvar`.
    """

    def __init__(self, recruit_threshold=RECRUIT_THRESHOLD,
                 recruit_cost=RECRUIT_COST):
        """Create the manager.

        Args:
            recruit_threshold: Minimum funds required to recruit a rider.
            recruit_cost: Amount deducted from funds per recruited rider.
        """
        self.recruit_threshold = recruit_threshold
        self.recruit_cost = recruit_cost

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return globalvar.get_value("system_funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("system_funds", int(value))

    @property
    def riders(self):
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def tick(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def is_running(self):
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request that the main loop terminate."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def idle_count(self):
        """Return the number of riders without active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def create_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            The newly created :class:`Rider`.
        """
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        self.funds = self.funds - self.recruit_cost
        logger.info("Recruited rider %d; funds now %d", rider_id, self.funds)
        return rider

    def recruit_if_needed(self, pending_count):
        """Recruit a rider when funds allow and demand exceeds idle capacity.

        Trigger: funds >= threshold and pending orders > idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new :class:`Rider`, or None if no recruitment happened.
        """
        if self.funds >= self.recruit_threshold and pending_count > self.idle_count():
            return self.create_rider()
        return None

    # ------------------------------------------------------------------
    # Simulation loop
    # ------------------------------------------------------------------
    def advance_tick(self):
        """Advance simulated time by one tick and move all riders.

        Exceptions raised by an individual rider are logged, and the rider
        is repaired so that the rest of the system keeps running.
        """
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery path
                logger.exception("Rider %d failed during tick; recovering",
                                 rider.rider_id)
                rider.recover()

    def check_consistency(self):
        """Verify every rider and repair any inconsistent state.

        Returns:
            Number of riders that had to be repaired.
        """
        repaired = 0
        for rider in self.riders:
            if not rider.check_consistency():
                repaired += 1
        return repaired

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return the full system state as a JSON-serialisable dict."""
        return {
            "system_funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "parameters": {
                "recruit_threshold": self.recruit_threshold,
                "recruit_cost": self.recruit_cost,
            },
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in globalvar.get_value("orders", [])],
        }

    def save_state(self, path):
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Recognised keys: ``initial_funds``, ``recruit_threshold``,
    ``recruit_cost``. Missing keys keep their defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dict of validated integer parameters.

    Raises:
        ValueError: If the file is not valid JSON or a value is not an integer.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("Cannot read configuration '%s': %s" % (path, exc))

    params = {}
    for key in ("initial_funds", "recruit_threshold", "recruit_cost"):
        if key in data:
            value = data[key]
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError("Configuration key '%s' must be an integer" % key)
            params[key] = value
    return params


def init_system(config_path=None):
    """Initialise global state and return a ready :class:`SystemManager`.

    Args:
        config_path: Optional JSON configuration file.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    params = load_config(config_path) if config_path else {}
    manager = SystemManager(
        recruit_threshold=params.get("recruit_threshold", RECRUIT_THRESHOLD),
        recruit_cost=params.get("recruit_cost", RECRUIT_COST),
    )
    manager.funds = params.get("initial_funds", INITIAL_FUNDS)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
