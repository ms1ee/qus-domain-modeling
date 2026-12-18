"""Shared battle-session logic: move records, cache flushing, undo, recovery, finish."""

import time


class BattleSession:
    """Base class for a two-player board battle.

    Player 1 always makes the first move. Each recorded move is a tuple
    (sequence_number, player_id, notation, timestamp). Moves are buffered and
    written to the database every CACHE_INTERVAL moves."""

    GAME_TYPE = "generic"
    CACHE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.records = []
        self.flushed = 0
        self.finished = False
        self.winner = None
        self.result_text = ""
        self._undo_info = None

    # ------------------------------------------------------------ utilities
    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_display_style()

    def _red_or_first_turn(self):
        return len(self.records) % 2 == 0

    def current_player(self):
        return self.player1 if self._red_or_first_turn() else self.player2

    def other_player(self, player):
        return self.player2 if player is self.player1 else self.player1

    def log(self, action, detail=""):
        if self.game_id is not None:
            self.db.log_operation(self.game_id, action, detail)

    # --------------------------------------------------------------- start
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self.log("start", f"{self.player1.name} vs {self.player2.name}")

    def restore(self, game_row, moves):
        """Recover an unfinished battle from database rows (data recovery)."""
        self.game_id = game_row["game_id"]
        self.start_time = game_row["start_time"]
        self.records = []
        self._undo_info = None
        for move in moves:
            if not self._apply_notation(move["notation"]):
                break
            self.records.append((len(self.records) + 1, move["player_id"],
                                 move["notation"], move["timestamp"]))
        self.flushed = len(self.records)
        if len(moves) > len(self.records):
            self.db.delete_moves_from(self.game_id, len(self.records) + 1)
        self.log("resume", f"recovered {len(self.records)} moves")

    # ------------------------------------------------------- record keeping
    def _record_move(self, notation):
        seq = len(self.records) + 1
        self.records.append((seq, self.current_player().player_id, notation, time.time()))
        if len(self.records) - self.flushed >= self.CACHE_INTERVAL:
            self.flush()

    def flush(self):
        if self.game_id is None:
            return
        pending = self.records[self.flushed:]
        if pending:
            self.db.append_moves(self.game_id, pending)
            self.flushed = len(self.records)

    def _drop_last_record(self):
        if not self.records:
            return
        self.records.pop()
        if self.flushed > len(self.records):
            self.db.delete_moves_from(self.game_id, len(self.records) + 1)
            self.flushed = len(self.records)

    def can_undo(self):
        return self._undo_info is not None and bool(self.records)

    # --------------------------------------------------------------- finish
    def finish(self, winner, status, reason):
        """End the battle. winner None means a draw. status: finished | forfeited."""
        if self.finished:
            return
        self.flush()
        self.finished = True
        self.winner = winner
        self.end_time = time.time()
        self.result_text = reason
        sequence = " ".join(r[2] for r in self.records)
        winner_id = winner.player_id if winner is not None else None
        self.db.finish_game(self.game_id, winner_id, self.end_time, len(self.records), sequence)
        if status != "finished":
            self.db.update_status(self.game_id, status)
        self.log(status, reason)

    def suspend(self):
        """Save progress and leave the battle unfinished (can be continued later)."""
        if self.game_id is None or self.finished:
            return
        self.flush()
        self.log("suspend", f"saved {len(self.records)} moves")

    # ------------------------------------------------------ subclass hooks
    def _apply_notation(self, notation):  # pragma: no cover - abstract
        raise NotImplementedError

    def undo(self):  # pragma: no cover - abstract
        raise NotImplementedError
