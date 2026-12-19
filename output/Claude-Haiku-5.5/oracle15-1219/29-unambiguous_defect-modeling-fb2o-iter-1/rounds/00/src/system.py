"""System-level resource management: funds, rider recruitment and clock."""

import json
import logging

import globalvar
from config import DEFAULT_CONFIG, load_config
from rider import Rider

logger = logging.getLogger(__name__)


class SimulationClock:
    """Simulated time measured in ticks."""

    def __init__(self):
        """Start the clock at tick 0."""
        self.current_tick = 0
        globalvar.set_value("tick", 0)

    def advance(self):
        """Advance time by one tick and return the new tick value."""
        self.current_tick += 1
        globalvar.set_value("tick", self.current_tick)
        return self.current_tick


class SystemManager:
    """Core manager for funds, riders, clock and system running state.

    Funds, riders and ID counter are stored in the global variable store so
    that every module shares the same data.
    """

    def __init__(self, config=None):
        """Initialise funds, rider list and clock from configuration.

        Args:
            config: Optional dict overriding ``DEFAULT_CONFIG`` values.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.recruitment_cost = int(self.config["recruitment_cost"])
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        globalvar.set_value("riders", [])
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("running", True)
        globalvar.set_value("system", self)
        self.clock = SimulationClock()
        self.ensure_minimum_riders()

    # ------------------------------------------------------------------
    # Properties backed by global variables
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """List of active riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def rider_id_counter(self):
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @property
    def running_state(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    @running_state.setter
    def running_state(self, value):
        globalvar.set_value("running", bool(value))

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def can_recruit(self):
        """Return True if a new rider can be afforded and the cap is not reached."""
        return (len(self.riders) < int(self.config["max_riders"])
                and self.funds >= self.recruitment_cost)

    def recruit_rider(self):
        """Create a new rider if funds and capacity allow.

        Returns:
            Rider or None: The newly recruited rider, or None on failure.
        """
        if len(self.riders) >= int(self.config["max_riders"]):
            logger.warning("Recruitment refused: maximum rider count reached.")
            return None
        if self.funds < self.recruitment_cost:
            logger.warning("Recruitment refused: insufficient funds (%s).", self.funds)
            return None
        self.funds = self.funds - self.recruitment_cost
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s; funds now %s.", new_id, self.funds)
        return rider

    def ensure_minimum_riders(self):
        """Recruit riders until the configured minimum is reached if affordable."""
        minimum = int(self.config["min_riders"])
        while len(self.riders) < minimum:
            if self.recruit_rider() is None:
                break

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------
    # Simulation control
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one tick and move every rider.

        Exceptions raised by an individual rider are logged and the rider is
        recovered, so one failure does not stop the whole simulation.
        """
        if not self.running_state:
            return
        self.clock.advance()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Error moving rider %s; recovering.", rider.rider_id)
                try:
                    rider.recover_state()
                except Exception:  # pylint: disable=broad-except
                    logger.exception("Recovery failed for rider %s.", rider.rider_id)

    def shutdown(self):
        """Stop the main loop."""
        self.running_state = False

    def save_state(self, path):
        """Write configuration, funds, riders and orders to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.clock.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("System state saved to %s", path)


def init_system(config_path=None):
    """Initialise global variables and create the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        SystemManager: The initialised system manager.
    """
    globalvar._init()  # pylint: disable=protected-access
    config = load_config(config_path)
    return SystemManager(config)
