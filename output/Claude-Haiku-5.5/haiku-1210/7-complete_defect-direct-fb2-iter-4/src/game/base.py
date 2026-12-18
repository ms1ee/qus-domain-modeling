"""Shared battle lifecycle: records, move caching, recovery, undo and results."""

import time

CACHE_INTERVAL = 5

RESULT_TEXT = {
    "five_in_a_row": "五连获胜",
    "forfeit": "认输",
    "resign": "认输",
    "checkmate": "将死对方",
    "stalemate": "无子可动（困毙）",
    "draw": "和棋",
}


class GameBase:
    """Common state and persistence logic for every board game.

    Subclasses implement _apply_move(token) -> bool and _undo_move().
    Move tokens are strings that are stored in the database as ';'-separated sequence.
    """

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.move_tokens = []
        self.finished = False
        self.winner = None
        self.result_reason = None
        self.undo_available = False

    # ----- turn helpers -----
    def current_index(self):
        """0 for player1 (first mover), 1 for player2."""
        return len(self.move_tokens) % 2

    def current_player(self):
        return self.players[self.current_index()]

    # ----- persistence -----
    def start_record(self):
        if self.game_id is not None:
            return
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self._log("start", f"{self.player1.name} vs {self.player2.name}")

    def restore(self, record):
        """Rebuild the game from an unfinished database record. Returns True on success."""
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        self.move_tokens = []
        self.undo_available = False
        self.finished = False
        tokens = [t for t in (record.get("move_sequence") or "").split(";") if t]
        for token in tokens:
            if not self._apply_move(token):
                return False
            self.move_tokens.append(token)
        self._log("resume", f"moves={len(tokens)}")
        return True

    def flush(self):
        if self.game_id is not None:
            self.db.save_moves(self.game_id, self.move_tokens)

    def _log(self, action, detail=""):
        if self.game_id is not None:
            self.db.log_operation(self.game_id, action, detail)

    # ----- move handling -----
    def _apply_move(self, token):
        raise NotImplementedError

    def _undo_move(self):
        raise NotImplementedError

    def _commit(self, token):
        """Record a move that has already been applied to the board."""
        self.move_tokens.append(token)
        self.undo_available = True
        if len(self.move_tokens) % CACHE_INTERVAL == 0:
            self.flush()
        self._log("move", token)

    def undo_last(self):
        """Undo only the last move, and only once per move."""
        if not self.undo_available or not self.move_tokens:
            return False
        token = self.move_tokens.pop()
        self._undo_move()
        self.undo_available = False
        self.flush()
        self._log("undo", token)
        return True

    # ----- ending -----
    def finish(self, winner_index, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = self.players[winner_index] if winner_index is not None else None
        self.result_reason = reason
        end_time = int(time.time())
        winner_id = self.winner.player_id if self.winner is not None else None
        tokens = list(self.move_tokens)
        self.db.finish_game(self.game_id, winner_id, end_time, len(tokens), ";".join(tokens))
        self.db.set_result_reason(self.game_id, reason)
        self._log("finish", reason)

    def suspend(self):
        """Save progress for a battle that is not finished yet."""
        if self.game_id is not None and not self.finished:
            self.flush()
            self._log("suspend", f"moves={len(self.move_tokens)}")

    def describe_result(self):
        if not self.finished:
            return ""
        reason = RESULT_TEXT.get(self.result_reason, self.result_reason or "")
        if self.winner is None:
            return reason or "和棋"
        return f"胜者：{self.winner.name}（{reason}）"

    @staticmethod
    def _confirm(prompt):
        return input(prompt).strip().lower() in ("y", "yes", "是")
