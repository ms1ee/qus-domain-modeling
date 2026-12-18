"""Shared battle infrastructure: move caching, operation logs and persistence."""

import time

BATCH_SIZE = 5
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def current_display_style(config_manager):
    """Return the configured board display style (defaults to standard)."""
    if config_manager is None:
        return "standard"
    return config_manager.get_display_style()


class BattleRecorder:
    """Keeps the move cache of one battle and flushes it to the database.

    Moves are cached in memory and written every BATCH_SIZE moves, so an
    abnormal exit only loses the moves that were not yet flushed.
    """

    def __init__(self, db_manager, game_type, player1, player2, batch_size=BATCH_SIZE):
        self.db_manager = db_manager
        self.game_type = game_type
        self.player1 = player1
        self.player2 = player2
        self.batch_size = batch_size
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.last_flushed_move = 0
        self.finished = False

    def start(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.log("start", f"{self.player1.name} vs {self.player2.name}")
        self.flush()

    def attach(self, game_id, start_time, moves):
        """Attach to an existing (unfinished) battle loaded from the database."""
        self.game_id = game_id
        self.start_time = start_time
        self.moves = [dict(m) for m in moves]
        self.last_flushed_move = len(self.moves)

    def add_move(self, side, notation):
        self.moves.append({"side": side, "notation": notation, "timestamp": time.time()})
        if len(self.moves) - self.last_flushed_move >= self.batch_size:
            self.flush()

    def undo_last_move(self):
        if not self.moves:
            return None
        move = self.moves.pop()
        self.flush()
        return move

    def flush(self):
        if self.game_id is None:
            return
        self.db_manager.save_moves(self.game_id, self.moves)
        self.last_flushed_move = len(self.moves)

    def log(self, operation_type, detail=""):
        if self.game_id is None:
            return
        self.db_manager.add_operation_log(self.game_id, operation_type, time.time(), detail)

    def finish(self, winner_id, end_time=None):
        end_time = end_time if end_time is not None else time.time()
        self.flush()
        sequence = " ".join(m["notation"] for m in self.moves)
        self.db_manager.finish_game(self.game_id, winner_id, end_time, len(self.moves), sequence)
        self.finished = True
        self.log("finish", f"winner={winner_id or 'draw'}")
