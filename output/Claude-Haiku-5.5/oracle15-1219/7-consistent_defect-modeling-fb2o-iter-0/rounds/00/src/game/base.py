"""Shared battle infrastructure: move caching, operation logging, persistence and command loop."""
import time

MOVE_CACHE_BATCH_SIZE = 5
OPERATION_TYPES = ("MOVE", "UNDO", "FORFEIT", "REPLACE")


class MoveCache:
    """Buffers moves and signals when a batch should be flushed to storage."""

    def __init__(self, batch_size=MOVE_CACHE_BATCH_SIZE):
        self.batch_size = batch_size
        self.pending_moves = 0

    def add_move(self):
        self.pending_moves += 1
        return self.pending_moves >= self.batch_size

    def clear(self):
        self.pending_moves = 0


class OperationLog:
    """In-memory operation log; entries are also persisted when a game is stored."""

    def __init__(self):
        self.entries = []

    def record(self, operation_type, description, timestamp=None):
        if operation_type not in OPERATION_TYPES:
            raise ValueError(f"unknown operation type: {operation_type}")
        entry = {
            "operation_type": operation_type,
            "timestamp": time.time() if timestamp is None else timestamp,
            "description": description,
        }
        self.entries.append(entry)
        return entry


class BattleBase:
    """Common state and behaviour for a two-player battle."""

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
        self.move_cache = MoveCache()
        self.operation_log = OperationLog()
        self.turn = 0  # 0: player1 to move, 1: player2 to move
        self.finished = False
        self.result = None
        self.winner = None

    # ---------- state helpers ----------
    @property
    def current_player(self):
        return self.player_for_turn(self.turn)

    def player_for_turn(self, turn):
        return self.player1 if turn == 0 else self.player2

    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def move_sequence(self):
        return " ".join(self.moves)

    # ---------- persistence ----------
    def start_record(self):
        if self.game_id is not None or self.db_manager is None:
            return
        if self.start_time is None:
            self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )

    def log_operation(self, operation_type, description):
        entry = self.operation_log.record(operation_type, description)
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.log_operation(
                self.game_id, operation_type, entry["timestamp"], description
            )
        return entry

    def flush(self):
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.update_game_progress(self.game_id, len(self.moves), self.move_sequence())
        self.move_cache.clear()

    def _record_move(self, token, description):
        self.moves.append(token)
        self.log_operation("MOVE", description)
        if self.move_cache.add_move():
            self.flush()

    def _finish(self, winner, result):
        self.finished = True
        self.winner = winner
        self.result = result
        self.end_time = time.time()
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                len(self.moves),
                self.move_sequence(),
                result,
            )
        self.move_cache.clear()

    # ---------- common actions ----------
    def forfeit(self):
        if self.finished:
            return False, "对局已结束"
        loser = self.current_player
        winner = self.player_for_turn(1 - self.turn)
        self.log_operation("FORFEIT", f"{loser.name} 认输")
        self._finish(winner, "forfeit")
        return True, f"{loser.name} 认输，{winner.name} 获胜"

    def undo(self):
        return False, "当前棋类不支持悔棋"

    def play_move(self, text):
        raise NotImplementedError

    def handle_command(self, text):
        command = text.strip().upper()
        if command == "U":
            return self.undo()
        if command == "F":
            return self.forfeit()
        return self.play_move(text)

    def result_text(self):
        if self.winner is None:
            return "对局结束（平局）"
        if self.result == "forfeit":
            return f"{self.winner.name} 获胜（对手认输）"
        return f"{self.winner.name} 获胜"

    # ---------- interactive loop ----------
    def title(self):
        raise NotImplementedError

    def status_text(self):
        raise NotImplementedError

    def help_text(self):
        raise NotImplementedError

    def render_board(self):
        raise NotImplementedError

    def run(self, input_func=input, output_func=print):
        """Run the interactive battle loop. Returns True if finished, False if saved and left."""
        self.start_record()
        output_func(self.title())
        while not self.finished:
            output_func(self.render_board())
            output_func(self.status_text())
            output_func(self.help_text())
            try:
                text = input_func("> ")
            except (EOFError, KeyboardInterrupt):
                text = "Q"
            text = (text or "").strip()
            if text.upper() == "Q":
                self.flush()
                output_func("对局已保存，可稍后通过 Continue Battle 继续。")
                return False
            if not text:
                continue
            ok, message = self.handle_command(text)
            output_func(message if ok else f"提示：{message}")
        output_func(self.render_board())
        output_func(f"对局结束：{self.result_text()}")
        return True
