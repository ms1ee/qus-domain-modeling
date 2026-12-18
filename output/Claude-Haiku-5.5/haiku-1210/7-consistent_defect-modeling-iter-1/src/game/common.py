"""Shared battle infrastructure: move records, write-behind battle cache and the base game flow."""

import time
from dataclasses import dataclass


@dataclass
class MoveRecord:
    move_number: int
    player_id: str
    turn_index: int
    notation: str
    from_pos: str
    to_pos: str
    timestamp: float
    undo_info: object = None
    score: float = 0.0
    is_undone: bool = False


class BattleCache:
    """Buffers moves and flushes them to the database every `flush_interval` moves."""

    def __init__(self, db_manager, battle_id=None, flush_interval=5):
        self.db_manager = db_manager
        self.battle_id = battle_id
        self.flush_interval = max(1, int(flush_interval))
        self.pending_moves = []
        self.last_flush_time = time.time()

    def add(self, record):
        self.pending_moves.append(record)
        if len(self.pending_moves) >= self.flush_interval:
            return self.flush()
        return 0

    def flush(self):
        if self.battle_id is None or not self.pending_moves:
            return 0
        rows = [(r.move_number, r.player_id, r.notation, r.timestamp) for r in self.pending_moves]
        self.db_manager.append_moves(self.battle_id, rows)
        count = len(rows)
        self.pending_moves = []
        self.last_flush_time = time.time()
        return count

    def discard_last(self, move_number):
        """Removes the last move from the unflushed buffer. Returns True if it was pending."""
        if self.pending_moves and self.pending_moves[-1].move_number == move_number:
            self.pending_moves.pop()
            return True
        return False


class BaseGame:
    """Common flow shared by all board games: start/resume, moves, undo, forfeit, persistence."""

    GAME_TYPE = "base"
    SIDE_LABELS = ("先手", "后手")

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = None
        self.moves = []
        self.operation_logs = []
        self.battle_id = None
        self.cache = None
        self.start_time = None
        self.end_time = None
        self.status = "ready"
        self.current_index = 0
        self.winner = None
        self.victory_result = None
        self.can_undo = False
        self._replaying = False

    # ------------------------------------------------------------ properties
    @property
    def is_finished(self):
        return self.status == "finished"

    @property
    def current_player(self):
        return self.players[self.current_index]

    @property
    def move_count(self):
        return len(self.moves)

    def current_side_label(self):
        return self.SIDE_LABELS[self.current_index]

    def _flush_interval(self):
        if self.config_manager is None:
            return 5
        return self.config_manager.flush_interval

    # ------------------------------------------------------------- lifecycle
    def start(self):
        if self.battle_id is not None:
            return self.battle_id
        self.start_time = time.time()
        self.battle_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.cache = BattleCache(self.db_manager, self.battle_id, self._flush_interval())
        self.status = "ongoing"
        self.log("START", f"{self.player1.name} vs {self.player2.name}")
        return self.battle_id

    def resume(self, battle_id, start_time, moves):
        """Restores an unfinished battle by replaying its stored moves (data recovery)."""
        if self.battle_id is not None:
            raise RuntimeError("game already started")
        self.battle_id = battle_id
        self.start_time = start_time
        self.cache = BattleCache(self.db_manager, battle_id, self._flush_interval())
        self.status = "ongoing"
        self._replaying = True
        try:
            for item in moves:
                if self.is_finished:
                    raise ValueError("stored moves continue past the end of the battle")
                if not self.apply_notation(item["notation"]):
                    raise ValueError(
                        f"move {item['move_number']} ({item['notation']}) cannot be replayed"
                    )
        finally:
            self._replaying = False
        self.can_undo = False
        self.log("RESUME", f"restored at move {len(self.moves)}")
        return len(self.moves)

    def log(self, operation_type, details=""):
        timestamp = time.time()
        self.operation_logs.append({
            "timestamp": timestamp,
            "operation_type": operation_type,
            "details": details,
        })
        if self.battle_id is not None and not self._replaying:
            self.db_manager.add_operation_log(self.battle_id, operation_type, details, timestamp)

    # ----------------------------------------------------------------- moves
    def record_move(self, notation, from_pos, to_pos, undo_info, score=0.0):
        """Registers a move that has already been applied to the board and passes the turn."""
        record = MoveRecord(
            move_number=len(self.moves) + 1,
            player_id=self.current_player.player_id,
            turn_index=self.current_index,
            notation=notation,
            from_pos=from_pos,
            to_pos=to_pos,
            timestamp=time.time(),
            undo_info=undo_info,
            score=score,
        )
        self.moves.append(record)
        self.can_undo = True
        if self.cache is not None and not self._replaying:
            self.cache.add(record)
        self.current_index = 1 - self.current_index
        return record

    def undo(self):
        """Undoes only the last move."""
        if self.is_finished:
            return False, "对局已结束，无法悔棋"
        if not self.moves:
            return False, "当前没有可以悔的棋"
        if not self.can_undo:
            return False, "只能悔棋一步（上一步已悔过）"
        record = self.moves.pop()
        self._restore(record.undo_info)
        record.is_undone = True
        self.current_index = record.turn_index
        self.can_undo = False
        if self.cache is not None and not self._replaying:
            if not self.cache.discard_last(record.move_number):
                self.db_manager.delete_move(self.battle_id, record.move_number)
        self.log("UNDO", record.notation)
        return True, f"已悔棋：撤销 {record.notation}"

    def forfeit(self, player=None):
        if self.is_finished:
            return "对局已结束"
        loser = player or self.current_player
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self.log("FORFEIT", loser.player_id)
        self.finish(winner, "forfeit")
        return f"{loser.name} 认输，{winner.name} 获胜"

    def finish(self, winner, reason=""):
        if self.is_finished:
            return
        self.end_time = time.time()
        self.status = "finished"
        self.winner = winner
        self.victory_result = winner.player_id if winner is not None else "draw"
        if self.battle_id is not None:
            if self.cache is not None:
                self.cache.flush()
            self.db_manager.finish_game(
                self.battle_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                len(self.moves),
                self.move_sequence(),
            )
        self.log("FINISH", f"{reason}: {self.victory_result}")

    def save_progress(self):
        """Persists an unfinished battle so it can be continued later."""
        if self.battle_id is None or self.is_finished:
            return False
        if self.cache is not None:
            self.cache.flush()
        self.db_manager.update_game_progress(
            self.battle_id, len(self.moves), self.current_player.player_id
        )
        self.log("SAVE", f"moves={len(self.moves)}")
        if self.config_manager is not None:
            self.config_manager.set("last_battle_id", self.battle_id)
        return True

    def move_sequence(self):
        return " ".join(record.notation for record in self.moves)

    # ------------------------------------------------- subclass responsibilities
    def render_board(self, style=None):
        raise NotImplementedError

    def apply_notation(self, notation):
        raise NotImplementedError

    def _restore(self, undo_info):
        raise NotImplementedError
