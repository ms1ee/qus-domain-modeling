"""System management: funds, rider recruitment, simulation clock and persistence."""

import json
import logging
import os

import globalvar
from config import get_setting, settings
from path_planner import validate_coordinate
from rider import STATE_NAMES, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages system funds, riders, the simulation clock and state persistence."""

    # ------------------------------------------------------------------ #
    # Funds and status
    # ------------------------------------------------------------------ #
    @property
    def funds(self):
        """Current system fund balance (integer, may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    def add_funds(self, amount):
        """Add (or subtract, if negative) funds.

        Args:
            amount (int): Amount to add.

        Returns:
            int: The new fund balance.
        """
        self.funds = self.funds + int(amount)
        return self.funds

    @property
    def riders(self):
        """The list of active riders."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self):
        """Current simulated time in ticks."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def shutdown(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------ #
    # Rider management
    # ------------------------------------------------------------------ #
    def recruit_rider(self):
        """Create a new idle rider and deduct the recruitment cost.

        Returns:
            Rider: The newly recruited rider.
        """
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        self.funds = self.funds - get_setting("recruit_cost")
        logger.info("Recruited rider %s", new_id)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds meet the threshold and the cap allows.

        Returns:
            list[Rider]: Riders created by this check (empty if none).
        """
        new_riders = []
        threshold = get_setting("recruit_threshold")
        max_riders = get_setting("max_riders")
        while self.funds >= threshold and len(self.riders) < max_riders:
            new_riders.append(self.recruit_rider())
        return new_riders

    def get_rider(self, rider_id):
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders from the system.

        Args:
            rider_id (int): Identifier of the rider to remove.

        Raises:
            KeyError: If the rider does not exist.
            ValueError: If the rider is busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise KeyError(f"rider {rider_id} does not exist")
        if rider.state != 0 or rider.orders:
            raise ValueError(f"rider {rider_id} is busy and cannot be removed")
        self.riders.remove(rider)

    # ------------------------------------------------------------------ #
    # Simulation clock
    # ------------------------------------------------------------------ #
    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves once, then recruitment is re-checked. A failing
        rider is resynchronised so that one error cannot stop the simulation.

        Returns:
            int: The new tick value.
        """
        current = globalvar.get_value("tick", 0) + 1
        globalvar.set_value("tick", current)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:
                logger.exception("Rider %s failed during tick; resynchronising", rider.rider_id)
                rider.resync()
        self.check_recruitment()
        return current

    # ------------------------------------------------------------------ #
    # Consistency
    # ------------------------------------------------------------------ #
    def consistency_check(self):
        """Verify and automatically repair system state.

        Returns:
            list[str]: Descriptions of issues found and repaired.
        """
        issues = []
        if not isinstance(self.funds, int):
            issues.append("funds were not an integer; reset to 0")
            self.funds = 0
        seen = set()
        for rider in list(self.riders):
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id} removed")
                self.riders.remove(rider)
                continue
            seen.add(rider.rider_id)
            issues.extend(rider.resync())
        max_id = max(seen) if seen else 0
        if globalvar.get_value("rider_id_counter", 0) < max_id:
            globalvar.set_value("rider_id_counter", max_id)
            issues.append("rider id counter repaired")
        for issue in issues:
            logger.warning("Consistency: %s", issue)
        return issues

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save_state(self, path):
        """Save funds, clock, rider positions and order history as JSON.

        In-flight orders are not persisted; riders are restored idle at their
        saved positions when the state is loaded.

        Args:
            path (str): Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "version": 1,
            "settings": dict(settings),
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                }
                for rider in self.riders
            ],
            "order_history": globalvar.get_value("order_history", []),
        }
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)

    def load_state(self, path):
        """Restore state from a JSON file written by :meth:`save_state`.

        The file is fully validated before any global state is changed.

        Args:
            path (str): Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is invalid.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"state file is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("state file must contain a JSON object")

        try:
            funds = int(data.get("funds", 0))
            tick = int(data.get("tick", 0))
            counter = int(data.get("rider_id_counter", 0))
            order_counter = int(data.get("order_counter", 0))
            riders = []
            for entry in data.get("riders", []):
                riders.append(
                    Rider(
                        int(entry["rider_id"]),
                        validate_coordinate(int(entry["x"])),
                        validate_coordinate(int(entry["y"])),
                        int(entry.get("speed", get_setting("default_speed"))),
                    )
                )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid state data: {exc}") from exc

        history = [item for item in data.get("order_history", []) if isinstance(item, dict)]
        counter = max([counter] + [rider.rider_id for rider in riders])

        globalvar.set_value("funds", funds)
        globalvar.set_value("tick", tick)
        globalvar.set_value("rider_id_counter", counter)
        globalvar.set_value("order_counter", order_counter)
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", [])
        globalvar.set_value("order_history", history)
        logger.info("State loaded from %s", path)


def init_system():
    """Initialize global variables and start the system.

    Sets the starting funds and recruits the initial rider(s) if the funds
    meet the recruitment threshold.

    Returns:
        SystemManager: The initialized system manager.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("funds", get_setting("start_funds"))
    manager.check_recruitment()
    logger.info("System initialised with %d rider(s)", len(manager.riders))
    return manager
