"""Battle flow shared by Gomoku and Xiangqi: persistence, logging and the input loop."""
from __future__ import annotations

import time
from typing import List, Tuple

FLUSH_INTERVAL = 5
SAVE_COMMANDS = ("save", "exit", "保存", "退出")
FORFEIT_COMMANDS = ("forfeit", "认输")


class BaseBattle:
    """Common state and workflow for a two-player board game battle."""

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager) -> None:
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.players = [player1, player2]
        self.current_index = 0
        self.moves: List[str] = []
        self.operation_log: List[str] = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self._pending: List[str] = []
        self._flushed = 0

    # ----------------------------------------------------------------- turns
    @property
    def current_player(self):
        return self.players[self.current_index]

    @property
    def opponent(self):
        return self.players[1 - self.current_index]

    def switch_turn(self) -> None:
        self.current_index = 1 - self.current_index

    def display_style(self) -> str:
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    # --------------------------------------------------------------- logging
    def log_operation(self, text: str) -> None:
        self.operation_log.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}")
        if self.config_manager is not None:
            self.config_manager.append_operation_log(text)

    # ----------------------------------------------------------- persistence
    def start(self) -> None:
        if self.game_id is not None:
            return
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.log_operation(f"开始对局 #{self.game_id}: {self.player1.name} vs {self.player2.name}")
        self.save_state()

    def record_move(self, token: str) -> None:
        """Queues a move for the database log; flushes every FLUSH_INTERVAL moves."""
        self._pending.append(token)
        if len(self._pending) >= FLUSH_INTERVAL:
            self.flush_moves()

    def flush_moves(self) -> None:
        if self.game_id is None or not self._pending:
            return
        self.db_manager.append_move_logs(self.game_id, self._flushed, self._pending)
        self._flushed += len(self._pending)
        self._pending = []

    def resync_moves(self) -> None:
        if self.game_id is None:
            return
        self.db_manager.replace_move_logs(self.game_id, self.moves)
        self._flushed = len(self.moves)
        self._pending = []

    def to_state(self) -> dict:
        return {
            "game_type": self.GAME_TYPE,
            "game_id": self.game_id,
            "player1_id": self.player1.player_id,
            "player2_id": self.player2.player_id,
            "moves": list(self.moves),
            "operation_log": list(self.operation_log),
        }

    def save_state(self) -> None:
        if self.config_manager is not None:
            self.config_manager.save_battle_state(self.to_state())

    def restore(self, state: dict) -> None:
        """Rebuilds the position from a saved snapshot (no output, no input)."""
        self.game_id = state.get("game_id")
        self.operation_log = list(state.get("operation_log", []))
        self.moves = []
        for token in state.get("moves", []):
            if not self.apply_move_token(str(token)):
                break
        self.resync_moves()

    def suspend(self) -> None:
        self.flush_moves()
        self.save_state()
        self.log_operation("对局暂存退出")

    def finish(self, winner) -> None:
        if self.finished:
            return
        self.winner = winner
        self.finished = True
        self.flush_moves()
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                int(time.time()),
                len(self.moves),
                ";".join(self.moves),
            )
        if self.config_manager is not None:
            self.config_manager.clear_battle_state()
        result = winner.name if winner is not None else "和棋"
        self.log_operation(f"对局结束: {result}")

    # ------------------------------------------------------------- main loop
    def run(self, input_func=input, output_func=print):
        """Interactive loop. Returns the winner Player, or None (draw or saved)."""
        if self.game_id is None:
            self.start()
        self.save_state()
        while not self.finished:
            output_func(self.render())
            output_func(self.status_line())
            try:
                raw = input_func("请输入走法或指令> ")
            except EOFError:
                raw = "save"
            text = (raw or "").strip()
            command = text.lower()
            if not command:
                continue
            if command in SAVE_COMMANDS:
                self.suspend()
                output_func("对局已保存，可通过“继续对局”恢复。")
                return None
            if command in FORFEIT_COMMANDS:
                output_func(f"{self.current_player.name} 认输。")
                self.log_operation(f"{self.current_player.name} 认输")
                self.finish(self.opponent)
                break
            if self.handle_extra(command, output_func):
                continue
            _, message = self.try_move(text)
            output_func(message)
        if self.finished:
            output_func(self.render())
            if self.winner is not None:
                output_func(f"对局结束，胜者：{self.winner.name}")
            else:
                output_func("对局结束，和棋。")
        return self.winner

    # ------------------------------------------------- hooks for subclasses
    def render(self) -> str:
        raise NotImplementedError

    def status_line(self) -> str:
        raise NotImplementedError

    def try_move(self, text: str) -> Tuple[bool, str]:
        raise NotImplementedError

    def apply_move_token(self, token: str) -> bool:
        """Applies a canonical move token to the position and appends it to moves."""
        raise NotImplementedError

    def handle_extra(self, command: str, output_func) -> bool:
        return False
