"""Command-line entry point for the Food Delivery Order Dispatch System."""

import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import Command, InputError, InputManager
from order import OrderManager
from path_planner import MAP_SIZE, PathPlanner, snap_to_grid
from rider import STATE_NAMES
from system import SystemManager, init_system

LOGGER = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Without arguments you will be prompted.
  status | s           Show funds, riders and their orders.
  orders | o           Show all orders.
  riders | r           Show every rider status record.
  map | m              Show the ASCII street map.
  tick [N] | t [N]     Skip N extra ticks (every command already advances 1).
  save [path]          Save state (funds, riders, orders) to JSON.
  history | h          Show command history.
  help | ?             Show this help.
  quit | exit | q | x  Leave the simulator.
  !!                   Repeat the previous command.
"""


class Application:
    """Owns the subsystems and runs the interactive command loop."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise the system and all managers.

        Args:
            config_path: Optional JSON configuration file path.
        """
        self.system = init_system(config_path)
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.orders = OrderManager()
        self.planner = PathPlanner()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def _prompt(self) -> str:
        """Return the prompt string including the current tick."""
        return f"[tick {self.system.current_tick}] food> "

    def run(self) -> None:
        """Run the main loop until the system stops or input ends.

        Each iteration processes one command and advances simulated time by
        one tick.
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            line = self.inputs.read_line(self._prompt())
            if not line.strip():
                continue
            try:
                cmd = self.inputs.parse(line)
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            self.inputs.record(cmd.text)
            try:
                self.handlers[cmd.name](cmd)
            except InputError as exc:
                print(f"Error: {exc}")
            except Exception:
                LOGGER.exception("Unexpected error while executing '%s'", cmd.text)
                print("Unexpected internal error; the system state was preserved. "
                      "See dispatch.log for details.")
            if self.system.is_running:
                self.system.advance_tick(1)
        print("Simulator stopped. Goodbye.")

    def cmd_start(self, cmd: Command) -> None:
        """Create and assign a new order, then show the route map."""
        values = list(cmd.arguments) if cmd.arguments else self._prompt_coordinates()
        if values is None:
            print("Order cancelled.")
            return
        rx, ry, cx, cy = InputManager.validate_coordinates(values)
        order, rider, added = self.orders.create_and_assign(
            (rx, ry), (cx, cy))
        route = self.planner.plan_route(
            [rider.position, order.res_pos, order.cus_pos], rider.speed)
        print(f"Order #{order.id} created.")
        print(f"  Restaurant: input ({rx},{ry}) -> grid {order.res_pos}")
        print(f"  Customer:   input ({cx},{cy}) -> grid {order.cus_pos}")
        if added:
            print(f"  New rider recruited: #{rider.rider_id} "
                  f"(funds now {self.system.funds})")
        else:
            print("  No new rider recruited.")
        print(f"  Assigned rider: #{rider.rider_id} at {rider.position}, "
              f"speed {rider.speed} units/tick, state {STATE_NAMES.get(rider.state)}")
        print(f"  Route (pickup + delivery leg): {route.total_distance} units, "
              f"~{route.estimated_ticks} ticks at speed {rider.speed}")
        print(self.display.render_map(riders=[rider], orders=[order],
                                      route_points=route.path_points))

    def _prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for the four coordinates of an order."""
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        values: List[int] = []
        for label in labels:
            while True:
                raw = self.inputs.read_line(
                    f"  {label} (0-{MAP_SIZE}, 'cancel' to abort): ").strip()
                if raw.lower() in ("cancel", "quit", "exit"):
                    return None
                try:
                    value = int(raw)
                except ValueError:
                    print(f"  '{raw}' is not an integer. Try again.")
                    continue
                if not 0 <= value <= MAP_SIZE:
                    print(f"  {value} is out of range 0-{MAP_SIZE}. Try again.")
                    continue
                values.append(value)
                break
        return values

    def cmd_status(self, cmd: Command) -> None:
        """Print the system snapshot."""
        riders = self.system.riders
        print(self.display.render_status(self.system.funds, riders,
                                         self.system.current_tick))
        for rider in riders:
            if rider.orders:
                ids = ", ".join(f"#{o.id}({o.status})" for o in rider.orders)
                print(f"  Rider {rider.rider_id} orders: {ids}")

    def cmd_orders(self, cmd: Command) -> None:
        """Print details of every order."""
        print(self.display.render_orders(self.orders.history))
        stats = self.orders.statistics()
        print(f"Completed: {stats['completed']}/{stats['total']}, "
              f"avg time {stats['average_time']} ticks, "
              f"avg efficiency {stats['average_efficiency']} units/tick")

    def cmd_riders(self, cmd: Command) -> None:
        """Print every recorded rider status change."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, cmd: Command) -> None:
        """Print the current street map."""
        print(self.display.render_map(riders=self.system.riders,
                                      orders=self.orders.active_orders()))

    def cmd_tick(self, cmd: Command) -> None:
        """Skip ahead by the requested number of ticks."""
        count = cmd.arguments[0] if cmd.arguments else 1
        self.system.advance_tick(count)
        print(f"Advanced {count} tick(s). Now at tick {self.system.current_tick}.")

    def cmd_save(self, cmd: Command) -> None:
        """Save the current state to a JSON file."""
        path = cmd.raw_args[0] if cmd.raw_args else None
        written = self.system.export_state(path)
        print(f"State saved to {written}.")

    def cmd_history(self, cmd: Command) -> None:
        """Print the command history."""
        history = self.inputs.command_history
        if not history:
            print("No commands yet.")
            return
        for index, text in enumerate(history, 1):
            print(f"  {index:>3}  {text}")

    def cmd_help(self, cmd: Command) -> None:
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, cmd: Command) -> None:
        """Stop the simulation."""
        self.system.stop()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list; the first item may be a config file path.

    Returns:
        Process exit code.
    """
    args = sys.argv[1:] if argv is None else argv
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config_path = args[0] if args else None
    app = Application(config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
