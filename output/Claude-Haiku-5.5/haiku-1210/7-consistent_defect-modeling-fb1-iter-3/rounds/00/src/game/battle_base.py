"""Shared battle state: move caching, operation log, persistence and input helpers."""
import time

MOVE_CACHE_INTERVAL = 5


class MoveCache:
    """Buffers move writes and flushes them to the database every N moves."""

    def __init__(self, db_manager, game_id=None, interval=MOVE_CACHE_INTERVAL):
        self.db = db_manager
        self.game_id = game_id
        self.interval = interval
        self.pending_move_count = 0
        self.last_flush_time = None

    def record_move(self, total_moves, move_sequence):
        self.pending_move_count += 1
        if self.pending_move_count >= self.interval:
            return self.flush(total_moves, move_sequence)
        return False

    def flush(self, total_moves, move_sequence):
        if self.game_id is None or self.db is None:
            return False
        self.db.update_moves(self.game_id, total_moves, move_sequence)
        self.pending_move_count = 0
        self.last_flush_time = time.time()
        return True


class OperationLog:
    def __init__(self):
        self.entries = []

    def add(self, operation_type, description):
        entry = {
            "entry_id": f"OP{len(self.entries) + 1:05d}",
            "operation_type": operation_type,
            "timestamp": time.time(),
            "description": description,
        }
        self.entries.append(entry)
        return entry

    def __len__(self):
        return len(self.entries)


class BattleBase:
    """Common functionality for both board games."""

    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.move_history = []
        self.cache = MoveCache(db_manager)
        self.op_log = OperationLog()
        self.winner = None
        self.finished = False
        self.current = player1

    # ----- helpers -----------------------------------------------------------
    def other_player(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def display_style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def move_sequence(self):
        return " ".join(self.move_history)

    def read_input(self, prompt):
        try:
            return input(prompt)
        except EOFError:
            return "q"

    def ensure_record(self):
        """Create the battle record in the database on first use."""
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.cache.game_id = self.game_id
        if self.config is not None:
            self.config.set_unfinished_battle(self.game_id)

    def restore(self, game_id, start_time, move_sequence):
        """Recover an unfinished battle by replaying its stored move sequence."""
        self.game_id = game_id
        self.start_time = start_time if start_time else time.time()
        self.cache.game_id = game_id
        if self.config is not None:
            self.config.set_unfinished_battle(game_id)
        for token in (move_sequence or "").split():
            if self.finished or not self.apply_notation(token):
                break
        self.cache.pending_move_count = 0
        self.op_log.add("restore", f"restored battle {game_id} with {len(self.move_history)} moves")

    def after_move(self, notation):
        self.move_history.append(notation)
        self.op_log.add("move", f"{self.current.name} played {notation}")
        self.cache.record_move(len(self.move_history), self.move_sequence())

    def flush(self):
        if self.game_id is not None:
            self.cache.flush(len(self.move_history), self.move_sequence())

    def finish(self, winner, victory_result):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.end_time = time.time()
        self.op_log.add("finish", victory_result)
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                len(self.move_history),
                self.move_sequence(),
                victory_result=victory_result,
            )
        if self.config is not None:
            self.config.set_unfinished_battle(None)

    def apply_notation(self, token):
        raise NotImplementedError
