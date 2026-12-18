"""System-level state management: funds, rider recruitment and simulation ticks."""

import json
import logging
import os

import constants
import globalvar
from constants import MAX_ORDERS_PER_RIDER, MAX_RIDERS, RECRUITMENT_COST
from rider import Rider

logger = logging.getLogger("dispatch.system")

PARAMETER_KEYS = (
    "recruitment_cost",
    "max_riders",
    "rider_speed",
    "max_orders_per_rider",
    "load_penalty",
    "delivery_fee",
)


def _apply_config(path):
    """Load system parameters from a JSON config file into the global store.

    Invalid or unreadable content is logged and ignored, leaving defaults in place.

    Args:
        path: Path to the JSON configuration file.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults", path, exc)
        return
    if not isinstance(data, dict):
        logger.warning("Config %s is not a JSON object; using defaults", path)
        return
    params = data.get("parameters", {})
    if not isinstance(params, dict):
        return
    if "initial_funds" in params:
        try:
            globalvar.set_value("funds", int(params["initial_funds"]))
        except (TypeError, ValueError):
            logger.warning("Invalid initial_funds in config; ignored")
    for key in PARAMETER_KEYS:
        if key not in params:
            continue
        try:
            value = int(params[key])
        except (TypeError, ValueError):
            logger.warning("Invalid value for %s in config; ignored", key)
            continue
        if value < 0:
            logger.warning("Negative value for %s in config; ignored", key)
            continue
        globalvar.set_value(key, value)


def init_system(config_path=None):
    """Initialise the global state with defaults and optional config overrides.

    Args:
        config_path: Optional path to a JSON config file.  Defaults to
            ``config.json`` in the project root when it exists.
    """
    globalvar._init()
    path = config_path or constants.CONFIG_FILE
    if os.path.exists(path):
        _apply_config(path)
    logger.info("System initialised (funds=%s)", globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, the rider fleet, simulated time and system health.

    All state lives in the ``globalvar`` store, so this class is a thin,
    stateless view over it.
    """

    # ------------------------------------------------------------------
    # Property accessors backed by globalvar
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """System fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value):
        globalvar.set_value("is_running", bool(value))

    @property
    def simulated_time(self):
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0))

    @simulated_time.setter
    def simulated_time(self, value):
        globalvar.set_value("simulated_time", int(value))

    @property
    def recruitment_cost(self):
        """Cost deducted from funds for each recruited rider."""
        return int(globalvar.get_value("recruitment_cost", RECRUITMENT_COST))

    @property
    def max_riders(self):
        """Maximum fleet size."""
        return int(globalvar.get_value("max_riders", MAX_RIDERS))

    @property
    def max_orders_per_rider(self):
        """Maximum number of queued orders per rider."""
        return int(globalvar.get_value("max_orders_per_rider", MAX_ORDERS_PER_RIDER))

    @property
    def riders(self):
        """The dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def has_available_capacity(self):
        """Return True when at least one rider can accept another order."""
        return any(len(r.orders) < self.max_orders_per_rider for r in self.riders)

    def recruit_rider(self):
        """Recruit a new rider if funds and fleet size allow.

        Returns:
            Rider | None: The new rider, or None when recruitment is not possible.
        """
        if len(self.riders) >= self.max_riders:
            logger.info("Recruitment skipped: fleet is at maximum size")
            return None
        if self.funds < self.recruitment_cost:
            logger.info("Recruitment skipped: insufficient funds (%s)", self.funds)
            return None
        self.funds = self.funds - self.recruitment_cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d at %s", rider.rider_id, rider.position)
        return rider

    def ensure_capacity(self):
        """Recruit a rider when no existing rider has spare capacity.

        Returns:
            bool: True when a new rider was added.
        """
        if self.has_available_capacity():
            return False
        return self.recruit_rider() is not None

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Every rider moves once.  Exceptions raised by one rider are logged and
        that rider is repaired so the rest of the simulation keeps running.
        """
        self.simulated_time = self.simulated_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %d failed during tick; repairing", rider.rider_id)
                self._repair_rider(rider)
        self.check_consistency()

    def _repair_rider(self, rider):
        """Restore a rider to a consistent state after an error."""
        rider.orders = [o for o in rider.orders if o.is_active()]
        rider.state = Rider.PICKING_UP if rider.orders else Rider.IDLE
        rider.special_case = False

    def check_consistency(self):
        """Verify and repair rider/order consistency.

        Returns:
            int: Number of repairs performed.
        """
        fixes = 0
        for rider in self.riders:
            active = [o for o in rider.orders if o.is_active()]
            if len(active) != len(rider.orders):
                rider.orders = active
                fixes += 1
            if rider.orders and rider.state == Rider.IDLE:
                rider.state = Rider.PICKING_UP
                fixes += 1
            elif not rider.orders and rider.state != Rider.IDLE:
                rider.state = Rider.IDLE
                rider.special_case = False
                fixes += 1
            if len(rider.orders) > self.max_orders_per_rider:
                logger.warning("Rider %d exceeds order capacity", rider.rider_id)
        if fixes:
            logger.warning("Consistency check repaired %d issue(s)", fixes)
        return fixes

    def stop(self):
        """Stop the main loop."""
        self.is_running = False

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    @staticmethod
    def _rider_to_dict(rider):
        """Return a JSON-serialisable summary of a rider."""
        return {
            "rider_id": rider.rider_id,
            "x": rider.x,
            "y": rider.y,
            "speed": rider.speed,
            "state": rider.state,
            "special_case": rider.special_case,
            "completed_count": rider.completed_count,
            "order_ids": [o.id for o in rider.orders],
        }

    def snapshot(self):
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "parameters": {key: globalvar.get_value(key) for key in PARAMETER_KEYS},
            "system": {
                "funds": self.funds,
                "rider_id_counter": self.rider_id_counter,
                "simulated_time": self.simulated_time,
            },
            "riders": [self._rider_to_dict(r) for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }

    def save_state(self, path=None):
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Target file; defaults to ``config.json`` in the project root.

        Returns:
            bool: True on success.
        """
        target = path or constants.CONFIG_FILE
        tmp_path = target + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(self.snapshot(), fh, indent=2)
            os.replace(tmp_path, target)
            return True
        except (OSError, TypeError, ValueError):
            logger.exception("Failed to save state to %s", target)
            return False
