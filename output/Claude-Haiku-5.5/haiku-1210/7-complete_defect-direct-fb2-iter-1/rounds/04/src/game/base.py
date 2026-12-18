"""Shared battle engine: move history, undo, periodic log caching and persistence."""
import time

LOG_FLUSH_INTERVAL = 5


def parse_int_tuple(text, length):
    """Parse a 'a,b,...' string into a tuple of ints of the given length, or None."""
    parts = str(text).split(",")
    if len(parts) != length:
        return None
    try:
        return tuple(int(part) for part in parts)
    except ValueError:
        return None


class BaseGame:
    """Common flow for two-player board games. Subclasses implement the rule hooks."""

    GAME_TYPE = ""
    SIDE_LABELS = ("先手", "后手")

    def __init__(self, player1, player2, db_manager, config_manager):
        # Constructing a game does not start it or read any input.
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = self._create_board()
        self.game_id = None
        self.start_time = None
        self.moves = []
        self._infos = []
        self.flushed_count = 0
        self.current_side = 0
        self.finished = False
        self.winner_side = None
        self.result = None
        self.undo_available = False

    # ------------------------------------------------------------------
    # Hooks for subclasses
    # ------------------------------------------------------------------
    def _create_board(self):
        raise NotImplementedError

    def _validate_move(self, move):
        raise NotImplementedError

    def _apply_on_board(self, move, mover):
        raise NotImplementedError

    def _revert_on_board(self, move, info, mover):
        raise NotImplementedError

    def _is_winning_move(self, move, mover):
        raise NotImplementedError

    def _after_move_message(self, move, mover):
        return ""

    def _board_full(self):
        return False

    def parse_input(self, text):
        raise NotImplementedError

    def parse_move_text(self, text):
        raise NotImplementedError

    def format_move(self, move):
        return ",".join(str(value) for value in move)

    def render(self):
        return self.board.render(self.config.get_display_style())

    # ------------------------------------------------------------------
    # Players
    # ------------------------------------------------------------------
    def player_of_side(self, side):
        return self.player1 if side == 0 else self.player2

    def current_player(self):
        return self.player_of_side(self.current_side)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.db.append_operation(self.game_id, "开始对局")
        return self.game_id

    def resume(self, game_id, start_time, move_texts):
        """Rebuild the in-memory state from logged moves (data recovery)."""
        self.game_id = game_id
        self.start_time = start_time
        for text in move_texts:
            move = self.parse_move_text(text)
            if move is None:
                raise ValueError(f"无法解析走法记录: {text}")
            ok, message = self._validate_move(move)
            if not ok:
                raise ValueError(f"走法记录不合法 ({text}): {message}")
            mover = self.current_side
            info = self._apply_on_board(move, mover)
            self.moves.append(move)
            self._infos.append(info)
            self.current_side = 1 - mover
        self.flushed_count = len(self.moves)
        self.undo_available = False
        self.db.append_operation(game_id, "恢复对局")

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def try_move(self, move):
        """Validate and play a move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束"
        ok, message = self._validate_move(move)
        if not ok:
            return False, message
        mover = self.current_side
        info = self._apply_on_board(move, mover)
        self.moves.append(move)
        self._infos.append(info)
        self.current_side = 1 - mover
        self.undo_available = True
        warning = self._after_move_message(move, mover)
        if self._is_winning_move(move, mover):
            self.finish(mover, "win")
            return True, "对局结束"
        if self._board_full():
            self.finish(None, "draw")
            return True, "棋盘已满，平局"
        self.flush()
        return True, warning or ""

    def undo(self):
        """Undo only the last move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法撤销"
        if not self.moves:
            return False, "当前没有可以撤销的步骤"
        if not self.undo_available:
            return False, "只能撤销上一步操作"
        move = self.moves.pop()
        info = self._infos.pop()
        self.current_side = 1 - self.current_side
        self._revert_on_board(move, info, self.current_side)
        if len(self.moves) < self.flushed_count:
            self.db.delete_logs_from(self.game_id, len(self.moves))
            self.flushed_count = len(self.moves)
        self.undo_available = False
        self.db.append_operation(self.game_id, f"撤销走法 {self.format_move(move)}")
        return True, "已撤销上一步"

    def flush(self, force=False):
        """Cache moves to the database every LOG_FLUSH_INTERVAL moves (or immediately when forced)."""
        pending = len(self.moves) - self.flushed_count
        if pending <= 0:
            return
        if not force and pending < LOG_FLUSH_INTERVAL:
            return
        texts = [self.format_move(move) for move in self.moves[self.flushed_count:]]
        self.db.append_logs(self.game_id, self.flushed_count, texts)
        self.flushed_count = len(self.moves)

    def finish(self, winner_side, result):
        if self.finished:
            return
        self.flush(force=True)
        winner_id = self.player_of_side(winner_side).player_id if winner_side is not None else None
        sequence = ";".join(self.format_move(move) for move in self.moves)
        self.db.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.moves), sequence, result=result
        )
        self.db.append_operation(self.game_id, f"对局结束: {result}")
        self.finished = True
        self.winner_side = winner_side
        self.result = result

    def forfeit(self, loser_side):
        self.finish(1 - loser_side, "forfeit")

    def suspend(self):
        """Persist progress and record the battle as unfinished."""
        if self.finished or self.game_id is None:
            return
        self.flush(force=True)
        self.db.append_operation(self.game_id, "中途退出，对局已保存")
        self.config.save_unfinished_game(self.game_id, self.GAME_TYPE)
