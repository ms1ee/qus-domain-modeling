"""Lottery process control: running, pausing, resuming and terminating rounds."""


class LotteryController:
    """Tracks the state of the lottery process."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    TERMINATED = "terminated"

    def __init__(self):
        self.state: str = self.IDLE
        self.current_draw_index: int = 0
        self.current_prize_name: str | None = None

    def start_round(self, prize_name: str) -> None:
        self.state = self.RUNNING
        self.current_draw_index = 0
        self.current_prize_name = prize_name

    def next_draw(self) -> int:
        """Advance to the next winner position and return its 1-based number."""
        self.current_draw_index += 1
        self.state = self.RUNNING
        return self.current_draw_index

    def pause(self) -> None:
        if self.state == self.RUNNING:
            self.state = self.PAUSED

    def resume(self) -> None:
        if self.state == self.PAUSED:
            self.state = self.RUNNING

    def terminate_round(self) -> None:
        self.state = self.TERMINATED

    def finish_round(self) -> None:
        self.state = self.IDLE
        self.current_prize_name = None
