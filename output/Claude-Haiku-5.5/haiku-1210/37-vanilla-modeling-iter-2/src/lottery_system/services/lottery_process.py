"""Lottery process state and operator control commands."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


COMMAND_PAUSE = "pause"
COMMAND_CONTINUE = "continue"
COMMAND_TERMINATE = "terminate"
VALID_COMMANDS = (COMMAND_PAUSE, COMMAND_CONTINUE, COMMAND_TERMINATE)

STATE_IDLE = "idle"
STATE_RUNNING = "running"
STATE_PAUSED = "paused"
STATE_FINISHED = "finished"


@dataclass
class ControlCommand:
    command_type: str
    issued_at: datetime = field(default_factory=datetime.now)


def parse_command(text: str) -> Optional[str]:
    normalized = (text or "").strip().lower()
    return normalized if normalized in VALID_COMMANDS else None


class LotteryProcess:
    """Tracks lottery state and applies pause / continue / terminate commands."""

    def __init__(self) -> None:
        self.state: str = STATE_IDLE
        self.current_winner_index: int = 0
        self.current_round_index: int = 0
        self.terminate_requested: bool = False
        self.commands: List[ControlCommand] = []

    @property
    def is_paused(self) -> bool:
        return self.state == STATE_PAUSED

    def start(self) -> None:
        self.state = STATE_RUNNING

    def start_round(self, round_index: int) -> None:
        self.current_round_index = round_index
        self.current_winner_index = 0
        self.terminate_requested = False
        if self.state != STATE_FINISHED:
            self.state = STATE_RUNNING

    def next_winner(self) -> int:
        self.current_winner_index += 1
        return self.current_winner_index

    def apply_command(self, text: str) -> str:
        command = parse_command(text)
        if command is None:
            return f"Unknown command '{(text or '').strip()}'. Valid commands: pause, continue, terminate."
        self.commands.append(ControlCommand(command))

        if command == COMMAND_PAUSE:
            if self.state == STATE_RUNNING:
                self.state = STATE_PAUSED
                return "Lottery paused. Type 'continue' to resume."
            return "Lottery is not running, so it cannot be paused."

        if command == COMMAND_CONTINUE:
            if self.state == STATE_PAUSED:
                self.state = STATE_RUNNING
                return "Lottery resumed."
            return "Lottery is not paused."

        # COMMAND_TERMINATE
        if self.state in (STATE_RUNNING, STATE_PAUSED):
            self.terminate_requested = True
            self.state = STATE_RUNNING
            return "Current round will be terminated and skipped."
        return "No active round to terminate."

    def end_round(self) -> None:
        self.terminate_requested = False
        if self.state != STATE_FINISHED:
            self.state = STATE_RUNNING

    def finish(self) -> None:
        self.state = STATE_FINISHED
        self.terminate_requested = False
