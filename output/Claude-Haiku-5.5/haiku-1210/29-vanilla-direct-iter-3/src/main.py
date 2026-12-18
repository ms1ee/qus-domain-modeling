"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import sys
from typing import Any, Dict, List

import globalvar
from display_manager import DisplayManager
from input_manager import InputManager
from order_model import grid_cell
from persistence import DEFAULT_CONFIG_PATH, load_config, save_state
from rider import Rider
from system import SystemManager

STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"

logger = logging.getLogger("dispatch")


def _configure_logging() -> None:
    """Send debug/diagnostic logs to a file so the console stays clean."""
    try:
        logging.basicConfig(
            filename=LOG_FILE,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.CRITICAL)


class DispatchApp:
    """Interactive command loop tying together all managers."""

    def __init__(self, config_path: str = DEFAULT_CONFIG_PATH,
                 state_path: str = STATE_FILE) -> None:
        """Load configuration, build the system and register command handlers."""
        self.config = load_config(config_path)
        self.system = SystemManager(self.config)
        self.display = DisplayManager()
        self.inp = InputManager()
        self.state_path = state_path
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive loop until the user quits."""
        self.inp.setup_history(int(self.config["history_length"]))
        print("Food Delivery Order Dispatch System (8x8 grid, 800x800 units)")
        print("Type 'help' for commands, 'quit' to exit.")
        while globalvar.get_value("running", True):
            try:
                line = self.inp.read_line()
            except KeyboardInterrupt:
                print()
                break
            if not line:
                continue
            try:
                name, args = self.inp.parse_command(line)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self.handlers[name](args)
            except (ValueError, RuntimeError) as exc:
                print(f"Error: {exc}")
            except Exception:  # pragma: no cover - safety net
                logger.exception("Unexpected error while running '%s'", name)
                print("Unexpected internal error. System state has been checked and recovered.")
                self._recover()
        self.shutdown()

    def _recover(self) -> None:
        """Repair inconsistent state and report the fixes."""
        for fix in self.system.recover():
            print(f"Recovered: {fix}")

    def snapshot(self) -> Dict[str, Any]:
        """Build a JSON-serialisable snapshot of the whole system."""
        history = globalvar.get_value("order_history", []) or []
        limit = int(self.config["history_length"])
        return {
            "time": self.system.time,
            "funds": self.system.funds,
            "config": self.config,
            "riders": [r.to_dict() for r in self.system.riders()],
            "active_orders": [o.to_dict() for o in self.system.orders.active_orders()],
            "order_history": [o.to_dict() for o in history[-limit:]],
        }

    def cmd_save(self, _args: List[str]) -> None:
        """Persist the current state to the JSON state file."""
        if save_state(self.state_path, self.snapshot()):
            print(f"State saved to {self.state_path}")
        else:
            print("Error: could not save state")

    def shutdown(self) -> None:
        """Save state on exit."""
        save_state(self.state_path, self.snapshot())
        print("Goodbye.")

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it and run it to completion with a route map."""
        if not args:
            args = self.inp.read_line(
                "Enter restaurant x y and customer x y (0-800): "
            ).split()
        rx, ry, cx, cy = self.inp.parse_coordinates(args)

        order = self.system.orders.create_order((rx, ry), (cx, cy))
        new_riders = self.system.dispatch()

        print(f"Order #{order.id} created at t={order.start_time}")
        print(f"  Restaurant ({rx}, {ry}) -> {self.display.format_cell(order.restaurant_pos)}")
        print(f"  Customer   ({cx}, {cy}) -> {self.display.format_cell(order.customer_pos)}")

        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            print(f"New rider added: {ids} (cost {self.config['recruit_cost']} each, "
                  f"funds now {self.system.funds})")
        else:
            print("No new rider added.")

        if order.rider_id is None:
            print(f"Order #{order.id} is queued: no rider is available and funds "
                  f"({self.system.funds}) are too low to recruit one.")
            return

        rider = self.system.find_rider(order.rider_id)
        start_pos = order.path[0] if order.path else (rider.x, rider.y)
        print(f"Assigned rider: #{rider.rider_id}, speed {rider.speed} units/tick, "
              f"start {start_pos}")

        ticks = self.system.run_until_completed(order, int(self.config["max_ticks"]))

        print("Route map:")
        print(self.display.render_map(
            markers=[(order.restaurant_pos, "S"), (order.customer_pos, "C")],
            paths=[order.path],
        ))
        print(f"Picked up at t={order.picked_up_time}, delivered at t={order.complete_time} "
              f"({ticks} tick(s) in total).")
        print(f"Distance {order.distance} units, time taken {order.time_taken} tick(s), "
              f"efficiency {order.efficiency:.2f} units/tick.")

    def cmd_status(self, _args: List[str]) -> None:
        """Show funds, rider count, rider details and consistency issues."""
        issues = self.system.check_consistency()
        print(self.display.format_status(self.system.funds, self.system.time,
                                         self.system.riders(), issues))

    def cmd_orders(self, _args: List[str]) -> None:
        """Show every order: completed history followed by active orders."""
        history = globalvar.get_value("order_history", []) or []
        everything = list(history) + self.system.orders.active_orders()
        print(self.display.format_orders(everything))

    def cmd_riders(self, _args: List[str]) -> None:
        """Show the recorded status-change log of all riders."""
        print(self.display.format_rider_log(self.system.riders()))

    def cmd_map(self, _args: List[str]) -> None:
        """Show the live ASCII map with riders, active orders and routes."""
        active = self.system.orders.active_orders()
        markers = []
        paths = []
        for order in active:
            markers.append((order.restaurant_pos, "S"))
            markers.append((order.customer_pos, "C"))
            if order.path:
                paths.append(order.path)
        print(self.display.render_map(riders=self.system.riders(),
                                      markers=markers, paths=paths))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = self.inp.parse_tick_count(args)
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s): t={self.system.time}, funds={self.system.funds}, "
              f"riders={len(self.system.riders())}, "
              f"active orders={len(self.system.orders.active_orders())}")

    def cmd_help(self, _args: List[str]) -> None:
        """Print the command list."""
        print(self.inp.help_text())

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)


def main() -> int:
    """Program entry point."""
    _configure_logging()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
