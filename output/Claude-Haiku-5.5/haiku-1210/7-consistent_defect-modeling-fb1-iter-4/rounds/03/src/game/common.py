"""Shared battle infrastructure: move records, operation logs, move cache and battle base."""
import time
from dataclasses import dataclass
from datetime import datetime

CACHE_BATCH_SIZE = 5
DEFAULT_STYLE = "standard"


@dataclass
class Move:
    sequence_number: int
    piece_symbol: str
    from_position: str
    to_position: str
    timestamp: datetime
    is_undone: bool = False


@dataclass
class OperationLog:
    operation_type: str
    timestamp: datetime
    description: str


class MoveCache:
    """Counts moves not yet persisted; a flush is due every batch_size moves."""

    def __init__(self, batch_size=CACHE_BATCH_SIZE):
        self.batch_size = batch_size
        self.pending_move_count = 0

    def register_move(self):
        self.pending_move_count += 1
        return self.pending_move_count >= self.batch_size

    def mark_flushed(self):
        self.pending_move_count = 0


class BattleBase:
    """Common state and persistence behaviour for all battle types."""

    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.cache = MoveCache()
        self.move_tokens = []
        self.op_log = []
        self.game_id = None
        self.start_time = None
        self.turn_index = 0  # 0 -> player1 to move, 1 -> player2 to move
        self.finished = False
        self.winner = None
        self.victory_result = None
        self.last_move = None

    def display_style(self):
        if self.config_manager is None:
            return DEFAULT_STYLE
        return self.config_manager.get_display_style()

    def current_player(self):
        return self.player1 if self.turn_index == 0 else self.player2

    def opponent_player(self):
        return self.player2 if self.turn_index == 0 else self.player1

    def log_operation(self, operation_type, description):
        self.op_log.append(OperationLog(operation_type, datetime.now(), description))

    def move_sequence_string(self):
        return " ".join(self.move_tokens)

    def start_record(self):
        """Create the battle record in the database for a new battle."""
        self.start_time = time.time()
        if self.db_manager is not None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self.log_operation("start", f"{self.GAME_TYPE} battle: {self.player1.name} vs {self.player2.name}")
        return self.game_id

    def attach_record(self, game_id, start_time=None):
        """Attach an existing (unfinished) database record for a resumed battle."""
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else time.time()
        self.log_operation("resume", f"battle #{game_id} resumed")

    def save_progress(self):
        if self.db_manager is None or self.game_id is None:
            return
        self.db_manager.save_progress(self.game_id, self.move_sequence_string(), len(self.move_tokens))
        self.cache.mark_flushed()

    def _after_move(self):
        if self.cache.register_move():
            self.save_progress()

    def can_undo(self):
        return self.last_move is not None and not self.finished

    def undo(self):
        """Undo only the most recent move."""
        if not self.can_undo():
            return False
        info = self.last_move
        self._revert_move(info)
        self.move_tokens.pop()
        self.turn_index = info["turn_index"]
        self.last_move = None
        self.log_operation("undo", f"undid move {info['token']}")
        self.save_progress()
        return True

    def _revert_move(self, info):
        raise NotImplementedError

    def forfeit(self):
        if self.finished:
            return
        loser = self.current_player()
        self.log_operation("forfeit", f"{loser.name} forfeited")
        self.finish(self.opponent_player(), "forfeit")

    def finish(self, winner, victory_result):
        if self.finished:
            return
        self.winner = winner
        self.finished = True
        self.victory_result = victory_result
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.move_tokens),
                self.move_sequence_string(),
            )
            self.db_manager.set_victory_result(self.game_id, victory_result)
        self.cache.mark_flushed()
        self.log_operation(
            "finish",
            f"result={victory_result}, winner={winner.name if winner is not None else 'draw'}",
        )
