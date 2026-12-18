"""Shared battle flow for all board games: input loop, undo, snapshots, result recording."""
import time
import unicodedata

GAP_BY_STYLE = {"compact": 0, "standard": 1, "expanded": 2}


def display_width(text):
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def pad_text(text, width=2):
    return text + " " * max(0, width - display_width(text))


def render_grid(cells, row_labels, col_labels, gap, extra_lines=None):
    """Renders a grid of pre-padded 2-column-wide cells with labels."""
    extra_lines = extra_lines or {}
    sep = " " * gap
    lines = ["   " + "".join(pad_text(lbl) + sep for lbl in col_labels)]
    for idx, row in enumerate(cells):
        lines.append(pad_text(row_labels[idx], 2) + " " + "".join(cell + sep for cell in row))
        if idx in extra_lines:
            lines.append(extra_lines[idx])
    return "\n".join(lines)


class BaseGame:
    """Common game flow. Subclasses implement board-specific hooks."""

    GAME_TYPE = ""
    GAME_NAME = ""
    SIDE_LABELS = ("先手", "后手")
    HELP_TEXT = ""

    def __init__(self, player1, player2, db_manager, config_manager,
                 input_func=None, output_func=None):
        if player1.player_id == player2.player_id:
            raise ValueError("两名玩家不能相同")
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self._input = input_func or input
        self._output = output_func or print
        self.game_id = None
        self.start_time = None
        self.current_side = 0
        self.history = []
        self.finished = False
        self.winner = None
        self.can_undo = False
        self._last_undo_info = None
        self._pending_cache = 0

    # ----------------------------------------------------------- utilities
    def _out(self, text=""):
        self._output(text)

    def player_of_side(self, side):
        return self.player1 if side == 0 else self.player2

    @property
    def current_player(self):
        return self.player_of_side(self.current_side)

    def _style(self):
        return self.config.get_board_style() if self.config else "standard"

    def _interval(self):
        return getattr(self.config, "snapshot_interval", 5) if self.config else 5

    def _log(self, action):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, action, time.time())

    def _save_snapshot(self):
        if self.game_id is None:
            return
        self.db.save_snapshot(self.game_id, len(self.history), " ".join(self.history), time.time())
        self._pending_cache = 0

    def _commit_move(self, token, undo_info):
        self.history.append(token)
        self.current_side ^= 1
        self._last_undo_info = undo_info
        self.can_undo = True
        self._pending_cache += 1
        if self._pending_cache >= self._interval():
            self._save_snapshot()

    def _undo(self):
        if not self.history:
            self._out("暂无可悔的棋步。")
            return
        if not self.can_undo:
            self._out("只能悔掉最近一步棋。")
            return
        token = self.history.pop()
        self._revert_move(self._last_undo_info)
        self.current_side ^= 1
        self.can_undo = False
        self._last_undo_info = None
        self._log(f"悔棋: {token}")
        self._save_snapshot()
        self._out("已悔棋。")

    def _forfeit(self):
        loser = self.current_side
        self._finish(loser ^ 1, "认输")

    def _finish(self, winner_side, reason):
        if self.finished:
            return
        self.finished = True
        end_time = time.time()
        if winner_side is None:
            self.winner = None
            winner_id = None
            text = f"和棋（{reason}）"
        else:
            self.winner = self.player_of_side(winner_side)
            winner_id = self.winner.player_id
            text = f"{self.winner.name} 获胜（{reason}）"
        self.db.finish_game(self.game_id, winner_id, end_time,
                            len(self.history), " ".join(self.history))
        self._log(f"对局结束: {reason}")
        self._out(f"\n对局结束：{text}")

    def _suspend(self):
        if self.game_id is not None and not self.finished:
            self._save_snapshot()
            self._log("中途退出，对局已保存")
            self._out("对局已保存，可在【继续对局】中恢复。")

    # ------------------------------------------------------- lifecycle
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("开始对局")

    def restore_from_snapshot(self, game_id):
        """Restores an unfinished battle from its latest recovery snapshot."""
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("对局不存在")
        self.game_id = game_id
        self.start_time = record["start_time"]
        snapshot = self.db.get_latest_snapshot(game_id)
        if snapshot is not None:
            state = snapshot["board_state"]
        else:
            state = record["move_sequence"]
        tokens = state.split() if state else []
        self.history = []
        self.current_side = 0
        self.finished = False
        for token in tokens:
            self._apply_token(token)
            self.history.append(token)
            self.current_side ^= 1
        self.can_undo = False
        self._last_undo_info = None
        self._pending_cache = 0
        self._log("恢复对局")

    def run(self):
        """Runs the interactive loop until the battle ends or is suspended."""
        if self.finished:
            self._out("该对局已经结束。")
            return self.winner
        if self.game_id is None:
            self.start_new()
        self._out(f"\n===== {self.GAME_NAME}：{self.player1.name} vs {self.player2.name} =====")
        self._out(self.HELP_TEXT)
        while not self.finished:
            self._out(self.render_board())
            side = self.current_side
            player = self.player_of_side(side)
            prompt = f"{player.name}（{self.SIDE_LABELS[side]}）请输入: "
            try:
                raw = self._input(prompt)
            except (EOFError, KeyboardInterrupt):
                self._suspend()
                return None
            text = (raw or "").strip()
            if not text:
                continue
            lowered = text.lower()
            if lowered in ("undo", "悔棋"):
                self._undo()
            elif lowered in ("giveup", "forfeit", "认输"):
                self._forfeit()
            elif lowered in ("save", "exit", "保存退出"):
                self._suspend()
                return None
            elif lowered in ("help", "帮助"):
                self._out(self.HELP_TEXT)
            elif self.handle_extra_command(lowered):
                pass
            else:
                self.process_input(text)
        return self.winner

    # ------------------------------------------------------- subclass hooks
    def handle_extra_command(self, lowered):
        return False

    def render_board(self):
        raise NotImplementedError

    def process_input(self, text):
        raise NotImplementedError

    def _apply_token(self, token):
        raise NotImplementedError

    def _revert_move(self, info):
        raise NotImplementedError
