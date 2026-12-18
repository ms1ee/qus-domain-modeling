"""System manager: funds, rider recruitment, simulation ticks and command loop."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order import OrderManager, find_best_rider_for_order
from order_model import STATUS_COMPLETED, Order
from path_planner import GridMap, PathPlanner
from rider import DEFAULT_SPEED, START_X, START_Y, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_FUNDS = 1000
RECRUIT_FUNDS_THRESHOLD = 300
RECRUIT_COST = 500
DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_ADVANCE_TICKS = 1000


class SystemManager:
    """Core coordinator for funds, riders, orders and the command loop.

    Global data (funds, riders, rider ID counter, running state, simulated
    time) is stored in the ``globalvar`` module and exposed as properties.
    """

    def __init__(self) -> None:
        """Create the managers used by the system."""
        self.grid_map = GridMap()
        self.path_planner = PathPlanner(self.grid_map)
        self.order_manager = OrderManager()
        self.display = DisplayManager()
        self.input_manager = InputManager()

    @property
    def funds(self) -> int:
        """System funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", DEFAULT_FUNDS))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running_state(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state", True))

    @running_state.setter
    def running_state(self, value: bool) -> None:
        globalvar.set_value("running_state", bool(value))

    @property
    def current_time(self) -> int:
        """Simulated tick counter."""
        return int(globalvar.get_value("current_time", 0))

    @current_time.setter
    def current_time(self, value: int) -> None:
        globalvar.set_value("current_time", int(value))

    def stop(self) -> None:
        """Request the main loop to exit."""
        self.running_state = False

    def recruit_rider(self) -> Rider:
        """Create a new rider at (400, 400) and charge the recruitment cost.

        Returns:
            The newly created rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        speed = int(globalvar.get_value("rider_speed", DEFAULT_SPEED))
        rider = Rider(self.rider_id_counter, START_X, START_Y, speed)
        self.riders.append(rider)
        self.funds = self.funds - RECRUIT_COST
        logger.info("Recruited rider #%d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def idle_rider_count(self) -> int:
        """Return the number of riders with no unfinished orders."""
        return sum(1 for rider in self.riders if rider.active_orders_count() == 0)

    def maybe_recruit(self) -> bool:
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Returns:
            True if a rider was recruited.
        """
        pending = self.order_manager.pending_count()
        idle = self.idle_rider_count()
        if self.funds >= RECRUIT_FUNDS_THRESHOLD and pending > idle:
            self.recruit_rider()
            return True
        return False

    def start_order(self, restaurant_x: int, restaurant_y: int,
                    customer_x: int, customer_y: int) -> Dict[str, Any]:
        """Create an order, recruit if needed, and assign it to the best rider.

        Args:
            restaurant_x: Restaurant x coordinate (0-800).
            restaurant_y: Restaurant y coordinate (0-800).
            customer_x: Customer x coordinate (0-800).
            customer_y: Customer y coordinate (0-800).

        Returns:
            Dictionary with keys "order", "rider", "new_rider", "route",
            "estimated_ticks".

        Raises:
            ValueError: If coordinates are invalid.
            RuntimeError: If no rider can be assigned.
        """
        order = self.order_manager.create_order((restaurant_x, restaurant_y),
                                                (customer_x, customer_y))
        try:
            new_rider = self.maybe_recruit()
            rider = find_best_rider_for_order(order)
            if rider is None:
                raise RuntimeError("No rider is available for this order.")
            self.order_manager.assign_order(order, rider)
        except Exception:
            self.order_manager.cancel_order(order)
            raise

        route, ticks = self.path_planner.simulate_route(
            rider.x, rider.y, [order.restaurant, order.customer], rider.speed)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route": route,
            "estimated_ticks": ticks,
        }

    def tick(self) -> List[Order]:
        """Advance the simulation by one unit of time.

        Every rider moves once. Failures in a single rider are logged and do
        not stop the other riders.

        Returns:
            Orders that were completed during this tick.
        """
        unfinished = self.order_manager.unfinished_orders()
        self.current_time = self.current_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:
                logger.exception("Rider #%d failed to move; state preserved", rider.rider_id)
        return [order for order in unfinished if order.status == STATUS_COMPLETED]

    def advance(self, ticks: int = 1) -> List[Order]:
        """Run ``ticks`` simulation steps and collect completed orders."""
        completed: List[Order] = []
        for _ in range(ticks):
            completed.extend(self.tick())
        return completed

    def check_consistency(self) -> List[str]:
        """Verify that rider states and order links are consistent.

        Returns:
            List of human-readable issue descriptions (empty if consistent).
        """
        issues: List[str] = []
        rider_ids = {rider.rider_id for rider in self.riders}
        for rider in self.riders:
            if rider.state != rider.expected_state():
                issues.append(f"Rider #{rider.rider_id} state {rider.state} "
                              f"does not match its active order.")
            for order in rider.orders:
                if order.assigned_rider_id != rider.rider_id:
                    issues.append(f"Order #{order.id} is listed under rider "
                                  f"#{rider.rider_id} but assigned to "
                                  f"#{order.assigned_rider_id}.")
        for order in self.order_manager.unfinished_orders():
            if order.assigned_rider_id not in rider_ids:
                issues.append(f"Order #{order.id} references unknown rider "
                              f"#{order.assigned_rider_id}.")
        return issues

    def to_state_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_time": self.current_time,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path: str) -> str:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_state_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path

    # ----- command loop -------------------------------------------------

    def run(self) -> None:
        """Run the interactive command loop until the user quits."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.running_state:
            try:
                raw = self.input_manager.read_command()
            except (KeyboardInterrupt, EOFError):
                print()
                break
            if not raw:
                continue
            try:
                self.execute(raw)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except RuntimeError as exc:
                print(f"Error: {exc}")
            except Exception:
                logger.exception("Unexpected error while executing '%s'", raw)
                print("Unexpected internal error. The system state was preserved; "
                      "see the log for details.")

    def execute(self, raw: str) -> None:
        """Dispatch one command line.

        Args:
            raw: Raw user input.

        Raises:
            ValueError: If the command or its arguments are invalid.
        """
        command, args = self.input_manager.resolve(raw)
        if command == "start":
            self._cmd_start(args)
        elif command == "status":
            self._cmd_status()
        elif command == "orders":
            print(self.display.render_orders(self.order_manager.orders))
        elif command == "riders":
            print(self.display.render_rider_logs(self.riders))
        elif command == "map":
            print(self.display.render_map(self.riders, self.order_manager.orders))
        elif command == "tick":
            self._cmd_tick(args)
        elif command == "save":
            path = args[0] if args else DEFAULT_STATE_FILE
            self.save_state(path)
            print(f"State saved to {path}.")
        elif command == "history":
            for index, entry in enumerate(self.input_manager.command_history, start=1):
                print(f"{index:>4}  {entry}")
        elif command == "help":
            print(HELP_TEXT)
        elif command in ("quit", "exit"):
            self.stop()
            print("Goodbye.")
        else:
            raise ValueError(f"Unknown command '{command}'. Type 'help' for the command list.")

    def _cmd_start(self, args: List[str]) -> None:
        """Handle the start command: create and assign an order."""
        if args:
            values = self.input_manager.parse_coordinates(args)
        else:
            values = self.input_manager.prompt_coordinates()
        result = self.start_order(*values)
        print(self.display.render_route_preview(result, result["rider"].speed))

    def _cmd_status(self) -> None:
        """Handle the status command, including consistency warnings."""
        print(self.display.render_status(self.funds, self.riders, self.current_time))
        issues = self.check_consistency()
        for issue in issues:
            print(f"Warning: {issue}")

    def _cmd_tick(self, args: List[str]) -> None:
        """Handle the tick command: advance the simulation."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not a valid tick count.")
            if not 1 <= count <= MAX_ADVANCE_TICKS:
                raise ValueError(f"Tick count must be between 1 and {MAX_ADVANCE_TICKS}.")
        completed = self.advance(count)
        print(f"Advanced {count} tick(s). Current time: {self.current_time}.")
        for order in completed:
            print(f"Order #{order.id} delivered by rider #{order.assigned_rider_id} "
                  f"at tick {order.completion_time} (time taken {order.time_taken}).")


def load_config(path: Optional[str]) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Args:
        path: Path to the JSON file, or None.

    Returns:
        Parsed configuration dictionary (empty if missing or invalid).
    """
    if not path:
        return {}
    if not os.path.exists(path):
        logger.warning("Config file %s not found; using defaults", path)
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("Config %s must contain a JSON object", path)
        return {}
    return data


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and create the system manager.

    Args:
        config_path: Optional JSON configuration file. Supported keys are
            "funds" (default 1000) and "rider_speed" (default 20).

    Returns:
        A ready-to-run SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    try:
        funds = int(config.get("funds", DEFAULT_FUNDS))
        speed = int(config.get("rider_speed", DEFAULT_SPEED))
    except (TypeError, ValueError):
        logger.error("Invalid numeric value in config; using defaults")
        funds, speed = DEFAULT_FUNDS, DEFAULT_SPEED
    globalvar.set_value("funds", funds)
    globalvar.set_value("rider_speed", speed)
    return SystemManager()
