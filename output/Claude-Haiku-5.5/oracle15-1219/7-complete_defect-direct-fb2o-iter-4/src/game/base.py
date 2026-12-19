"""Shared battle-session logic: persistence, move caching, logging and resume."""

import time

FLUSH_INTERVAL = 5
VALID_BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


class BaseGame:
    """Common lifecycle for a two-player battle.

    Subclasses implement _run(), _replay_move() and set GAME_TYPE.
    Constructing a game never starts it or reads input.
    """

    GAME_TYPE = None

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []
        self.flushed_count = 0
        self.finished = False
        self.winner = None
        self.is_draw = False
        self.operation_log = []

    # ----- configuration -----
    def get_board_style(self):
        style = getattr(self.config_manager, "board_style", None)
        return style if style in VALID_BOARD_STYLES else DEFAULT_BOARD_STYLE

    # ----- logging / time -----
    @staticmethod
    def _now():
        return int(time.time())

    def _log(self, operation, detail=""):
        timestamp = self._now()
        self.operation_log.append((timestamp, operation, detail))
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.add_operation_log(self.game_id, operation, detail, timestamp)

    # ----- persistence -----
    def _create_record(self):
        self.start_time = self._now()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self.config_manager.mark_unfinished(self.game_id, self.GAME_TYPE)
        self._log("start", f"{self.player1.name} vs {self.player2.name}")

    def _register_move(self, player, text, extra):
        """Append a move to history; flush cache every FLUSH_INTERVAL moves."""
        move = {
            "index": len(self.moves) + 1,
            "player_id": player.player_id,
            "text": text,
            "timestamp": self._now(),
        }
        move.update(extra)
        self.moves.append(move)
        if len(self.moves) % FLUSH_INTERVAL == 0:
            self.flush_moves()
        return move

    def _pop_last_move(self):
        move = self.moves.pop()
        if self.game_id is not None and self.flushed_count >= move["index"]:
            self.db_manager.delete_move(self.game_id, move["index"])
            self.flushed_count = move["index"] - 1
        return move

    def flush_moves(self):
        """Write cached moves to the database."""
        if self.game_id is None or self.db_manager is None:
            return
        pending = self.moves[self.flushed_count:]
        if pending:
            self.db_manager.save_moves(
                self.game_id,
                [(m["index"], m["player_id"], m["text"], m["timestamp"]) for m in pending],
            )
            self.flushed_count = len(self.moves)
        self.db_manager.update_total_moves(self.game_id, len(self.moves))

    def _move_key_sequence(self):
        return " ".join(move["text"] for move in self.moves)

    def _player_of(self, *args):
        raise NotImplementedError

    def _finish(self, winner, draw=False):
        self.end_time = self._now()
        self.winner = winner
        self.is_draw = draw
        self.finished = True
        if self.game_id is not None:
            self.flush_moves()
            winner_id = winner.player_id if winner is not None else None
            self.db_manager.finish_game(
                self.game_id, winner_id, self.end_time, len(self.moves),
                self._move_key_sequence(),
            )
            self._log("finish", "draw" if draw else (winner.name if winner else ""))
            self.config_manager.clear_unfinished()

    def suspend(self):
        """Save the in-progress battle so it can be resumed later."""
        if self.finished or self.game_id is None:
            return
        self.flush_moves()
        self.config_manager.mark_unfinished(self.game_id, self.GAME_TYPE)
        self._log("suspend", f"moves={len(self.moves)}")

    def restore(self, game_record, move_records):
        """Rebuild an unfinished battle from stored records (data recovery)."""
        if self.game_id is not None:
            raise RuntimeError("Game already has a record")
        self.game_id = game_record["game_id"]
        self.start_time = game_record["start_time"]
        for record in move_records:
            if not self._replay_move(record["player_id"], record["move_text"], record["timestamp"]):
                raise ValueError(f"第 {record['move_index']} 手数据无法恢复")
        self.flushed_count = len(self.moves)
        self.config_manager.mark_unfinished(self.game_id, self.GAME_TYPE)
        self._log("resume", f"moves={len(self.moves)}")

    # ----- lifecycle -----
    def start(self, input_func=input, output_func=print):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        try:
            if self.game_id is None:
                self._create_record()
            return self._run(input_func, output_func)
        except (EOFError, KeyboardInterrupt):
            self.suspend()
            output_func("对局已挂起并保存，可通过『继续对局』恢复。")
            return "suspended"

    def _run(self, input_func, output_func):
        raise NotImplementedError

    def _replay_move(self, player_id, text, timestamp):
        raise NotImplementedError
