"""Shared battle infrastructure: persistence caching, operation logs and finishing."""
import time

CACHE_INTERVAL = 5


class BaseGame:
    """Common state and persistence helpers for board game battles."""

    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.move_tokens = []
        self.finished = False
        self.winner = None
        self.end_reason = ""

    @property
    def total_moves(self):
        return len(self.move_tokens)

    def _display_style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_display_style()

    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _start_record(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )

    def _sequence_text(self):
        return " ".join(self.move_tokens)

    def _cache(self):
        """Store the current progress and a snapshot in the database."""
        if self.game_id is None:
            return
        sequence = self._sequence_text()
        self.db.update_progress(self.game_id, len(self.move_tokens), sequence)
        self.db.save_snapshot(self.game_id, len(self.move_tokens), time.time(), sequence)

    def _cache_if_due(self):
        if self.move_tokens and len(self.move_tokens) % CACHE_INTERVAL == 0:
            self._cache()

    def _log(self, operation_type, details):
        if self.game_id is not None:
            self.db.log_operation(self.game_id, operation_type, time.time(), details)

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.end_reason = reason
        if self.game_id is not None:
            winner_id = winner.player_id if winner else None
            self.db.finish_game(
                self.game_id, winner_id, time.time(), len(self.move_tokens), self._sequence_text()
            )
        winner_name = winner.name if winner else "平局"
        self._log("finish", f"{reason}; winner={winner_name}")

    def _announce_winner(self):
        if self.winner is not None:
            print(f"对局结束：{self.winner.name} 获胜（{self.end_reason}）")
        else:
            print("对局结束：平局")
