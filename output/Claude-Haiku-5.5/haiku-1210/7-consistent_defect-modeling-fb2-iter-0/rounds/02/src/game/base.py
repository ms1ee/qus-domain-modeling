"""Shared battle infrastructure: move history, 5-move caching, undo, forfeit, recovery."""

import time

from data.database import STATUS_IN_PROGRESS, STATUS_UNFINISHED


class BaseBattle:
    GAME_TYPE = ""
    CACHE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager=None):
        if player1 is None or player2 is None:
            raise ValueError("two players are required")
        if player1.player_id == player2.player_id:
            raise ValueError("the two players must be different")
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.history = []
        self.operation_log = []
        self.finished = False
        self.winner_index = None
        self.result_text = ""
        self.saved = False
        self.start_time = None
        self._pending = []
        self._last_undo = None

    # ------------------------------------------------------------------
    # accessors
    # ------------------------------------------------------------------
    @property
    def display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.board_display_style

    def player_for_index(self, index):
        return self.player1 if index == 0 else self.player2

    def current_index(self):
        return len(self.history) % 2

    def current_player(self):
        return self.player_for_index(self.current_index())

    def move_sequence(self):
        return " ".join(entry["coordinate"] for entry in self.history)

    def side_label(self, index):
        raise NotImplementedError

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def start(self):
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.log_operation("START", f"{self.player1.name} vs {self.player2.name}")

    def resume(self, game_id):
        """Rebuild the in-memory battle from the moves stored in the database."""
        record = self.db_manager.get_game(game_id)
        if record is None:
            raise ValueError(f"game {game_id} not found")
        if record["status"] not in (STATUS_IN_PROGRESS, STATUS_UNFINISHED):
            raise ValueError(f"game {game_id} is not resumable")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.history = []
        self._pending = []
        self._last_undo = None
        for row in self.db_manager.get_moves(game_id):
            undo_info = self._apply_move_silently(row["coordinate"])
            if undo_info is None:
                raise ValueError(f"cannot restore move {row['move_index']}")
            player_index = self.current_index()
            self.history.append({
                "index": row["move_index"],
                "coordinate": row["coordinate"],
                "side": self.side_label(player_index),
                "player_index": player_index,
                "timestamp": row["timestamp"],
                "undo": undo_info,
            })
        self.db_manager.update_game_progress(
            game_id, STATUS_IN_PROGRESS, len(self.history), self.move_sequence(), None
        )
        self.log_operation("RESUME", f"restored {len(self.history)} moves")
        return True

    def _apply_move_silently(self, coordinate):
        """Subclass hook: apply a stored coordinate; return undo info or None."""
        raise NotImplementedError

    def _revert_move(self, entry):
        """Subclass hook: restore the board for an undone move."""
        raise NotImplementedError

    # ------------------------------------------------------------------
    # logging and caching
    # ------------------------------------------------------------------
    def log_operation(self, operation_type, detail):
        timestamp = time.time()
        self.operation_log.append({
            "type": operation_type,
            "timestamp": timestamp,
            "detail": detail,
        })
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation_type, timestamp, detail)

    def _record_move(self, coordinate, undo_info):
        player_index = self.current_index()
        index = len(self.history) + 1
        timestamp = time.time()
        entry = {
            "index": index,
            "coordinate": coordinate,
            "side": self.side_label(player_index),
            "player_index": player_index,
            "timestamp": timestamp,
            "undo": undo_info,
        }
        self.history.append(entry)
        self._pending.append((index, coordinate, entry["side"], timestamp))
        self._last_undo = entry
        if len(self._pending) >= self.CACHE_INTERVAL:
            self.flush_cache()
        return entry

    def flush_cache(self, force=False):
        """Write cached moves and a snapshot to the database."""
        if not self._pending and not force:
            return
        if self.db_manager is None or self.game_id is None:
            self._pending.clear()
            return
        if self._pending:
            self.db_manager.save_moves(self.game_id, list(self._pending))
            self._pending.clear()
        self.db_manager.save_snapshot(
            self.game_id, len(self.history), self.move_sequence(), time.time()
        )

    # ------------------------------------------------------------------
    # undo / forfeit / finish / save
    # ------------------------------------------------------------------
    def undo(self):
        """Undo only the most recent move."""
        if self.finished or self._last_undo is None or not self.history:
            return False
        entry = self._last_undo
        self._last_undo = None
        self.flush_cache(force=True)
        self.history.pop()
        self._revert_move(entry)
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.delete_moves_from(self.game_id, entry["index"])
            self.db_manager.save_snapshot(
                self.game_id, len(self.history), self.move_sequence(), time.time()
            )
        self.log_operation("UNDO", f"undo move {entry['index']} {entry['coordinate']}")
        return True

    def forfeit(self, index=None):
        if self.finished:
            return False
        loser = self.current_index() if index is None else index
        winner = 1 - loser
        self._finish(
            winner,
            f"{self.player_for_index(loser).name} 认输，{self.player_for_index(winner).name} 获胜",
        )
        return True

    def _finish(self, winner_index, text):
        if self.finished:
            return
        if self.game_id is None:
            self.start()
        self.finished = True
        self.winner_index = winner_index
        self.result_text = text
        self.flush_cache(force=True)
        winner_id = (
            self.player_for_index(winner_index).player_id if winner_index is not None else None
        )
        self.db_manager.finish_game(
            self.game_id, winner_id, time.time(), len(self.history), self.move_sequence()
        )
        self.log_operation("FINISH", text)

    def save_and_exit(self):
        if self.game_id is None or self.finished:
            return False
        self.flush_cache(force=True)
        self.db_manager.update_game_progress(
            self.game_id, STATUS_UNFINISHED, len(self.history), self.move_sequence(), time.time()
        )
        self.saved = True
        self.log_operation("SAVE_EXIT", f"saved after {len(self.history)} moves")
        return True

    # ------------------------------------------------------------------
    # I/O helpers
    # ------------------------------------------------------------------
    def _read_input(self, prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            return "s"

    def _print_recent_moves(self, count=6):
        if not self.history:
            print("（尚无走子）")
            return
        recent = self.history[-count:]
        text = "  ".join(f"{e['index']}.{e['side']}:{e['coordinate']}" for e in recent)
        print(f"最近走法: {text}")
