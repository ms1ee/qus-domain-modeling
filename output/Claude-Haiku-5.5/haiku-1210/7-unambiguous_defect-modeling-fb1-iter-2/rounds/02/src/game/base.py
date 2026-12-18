"""Shared battle session logic: command loop, move history, undo, forfeit, caching and recording."""
import time

CACHE_INTERVAL = 5
STYLE_GAPS = {"compact": "", "standard": " ", "expanded": "   "}
HELP_TEXT = (
    "命令: <落子坐标> 落子 | undo 悔棋(仅上一步) | forfeit 认输 | "
    "tip 提示(残局) | save 保存并返回大厅 | help 帮助"
)


def render_grid(cells, col_labels, row_labels, style="standard", river_after=None):
    """Render a 2D list of display strings as an ASCII board in the given style."""
    gap = STYLE_GAPS.get(style, " ")
    pad = max(len(str(label)) for label in row_labels) + 1
    lines = [" " * pad + gap.join(col_labels)]
    for index, row in enumerate(cells):
        label = str(row_labels[index])
        lines.append(f"{label:>{pad - 1}} " + gap.join(row))
        if river_after is not None and index == river_after:
            lines.append(" " * pad + "楚  河" + " " * (len(gap) * 6 + 4) + "汉  界")
    return "\n".join(lines)


class BaseBattle:
    """Common behaviour for a two-player battle. Subclasses implement the rules."""

    GAME_TYPE = ""
    GAME_NAME = ""
    SIDES = ("A", "B")
    SIDE_NAMES = {}
    SUPPORTS_UNDO = False
    SUPPORTS_TIP = False

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.move_history = []
        self.finished = False
        self.winner_side = None
        self.operation_logs = []
        self.input_func = input
        self.output_func = print
        self._undo_available = False

    # ----- helpers -----
    def out(self, text=""):
        self.output_func(text)

    def display_style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_display_style()

    def side_to_move(self):
        """Side that moves next, determined by the number of moves already played."""
        return self.SIDES[len(self.move_history) % 2]

    def player_for_side(self, side):
        return self.player1 if side == self.SIDES[0] else self.player2

    def current_player(self):
        return self.player_for_side(self.side_to_move())

    def winner_player(self):
        if self.winner_side is None:
            return None
        return self.player_for_side(self.winner_side)

    def side_label(self, side):
        return self.SIDE_NAMES.get(side, side)

    # ----- lifecycle -----
    def start_record(self):
        """Create the battle record in the database (once)."""
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.log_operation("start", f"开始对局 {self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, start_time, moves):
        """Restore an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time
        for index, text in enumerate(moves):
            try:
                notation = self._apply_move(text)
            except ValueError as exc:
                raise ValueError(f"第 {index + 1} 步 '{text}' 无法恢复: {exc}") from exc
            self.move_history.append(notation)
        self._undo_available = False
        self.log_operation("resume", f"恢复对局，已重放 {len(self.move_history)} 步")

    def log_operation(self, operation_type, description):
        timestamp = time.time()
        self.operation_logs.append((timestamp, operation_type, description))
        if self.game_id is not None:
            self.db.append_operation_log(self.game_id, timestamp, operation_type, description)

    def flush_cache(self):
        """Write cached moves and a recovery snapshot to the database."""
        if self.game_id is None:
            return
        state = {"game_type": self.GAME_TYPE, "moves": list(self.move_history)}
        import json
        self.db.cache_game_progress(
            self.game_id,
            " ".join(self.move_history),
            len(self.move_history),
            time.time(),
            json.dumps(state, ensure_ascii=False),
        )

    def submit_move(self, text):
        """Try to play a move. Returns True if the move was accepted."""
        player = self.current_player()
        try:
            notation = self._apply_move(text)
        except ValueError as exc:
            self.out(f"错误: {exc}")
            return False
        self.move_history.append(notation)
        self._undo_available = self.SUPPORTS_UNDO
        self.log_operation("move", f"{player.name} 走子 {notation}")
        if len(self.move_history) % CACHE_INTERVAL == 0:
            self.flush_cache()
        if self.finished:
            self._conclude()
        else:
            hint = self._post_move_hint()
            if hint:
                self.out(hint)
        return True

    def undo(self):
        """Undo only the last move (one step)."""
        if not self.SUPPORTS_UNDO:
            self.out("该棋种不支持悔棋。")
            return False
        if not self._undo_available or not self.move_history:
            self.out("只能撤销上一步落子。")
            return False
        notation = self.move_history[-1]
        if not self._undo_last():
            self.out("无法撤销。")
            return False
        self.move_history.pop()
        self._undo_available = False
        self.log_operation("undo", f"撤销 {notation}")
        self.flush_cache()
        self.out(f"已撤销 {notation}")
        return True

    def forfeit(self):
        if self.finished:
            return
        loser = self.current_player()
        self.winner_side = self.SIDES[(len(self.move_history) + 1) % 2]
        self.finished = True
        self.log_operation("forfeit", f"{loser.name} 认输")
        self.out(f"{loser.name} 认输。")
        self._conclude()

    def suspend(self):
        """Save progress and leave the battle unfinished."""
        self.flush_cache()
        self.log_operation("suspend", "对局暂存为未完成状态")
        self.out("对局已保存，可在主菜单选择「继续对局」恢复。")

    def _conclude(self):
        winner = self.winner_player()
        if winner is not None:
            self.log_operation("finish", f"对局结束，胜者 {winner.name}")
        else:
            self.log_operation("finish", "对局结束，和棋")
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.move_history),
                " ".join(self.move_history),
            )

    def _result_text(self):
        winner = self.winner_player()
        if winner is None:
            return "对局结束，和棋。"
        return f"对局结束，胜者: {winner.name}"

    def show_tip(self):
        self.out(self._tip_text())

    def run(self):
        """Interactive command loop. Returns True if the battle finished."""
        self.start_record()
        self.out(f"=== {self.GAME_NAME} 对局 ===")
        self.out(f"{self.player1.name}  vs  {self.player2.name}")
        while not self.finished:
            self.out(self._render())
            side = self.side_to_move()
            self.out(f"轮到 {self.current_player().name}（{self.side_label(side)}）")
            try:
                raw = self.input_func("请输入: ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                self.suspend()
                return False
            text = raw.strip()
            command = text.lower()
            if not text:
                continue
            if command in ("help", "?"):
                self.out(HELP_TEXT)
            elif command in ("save", "exit", "quit"):
                self.suspend()
                return False
            elif command in ("forfeit", "resign"):
                self.forfeit()
            elif command == "undo":
                self.undo()
            elif command == "tip":
                if self.SUPPORTS_TIP:
                    self.show_tip()
                else:
                    self.out("该棋种不支持提示。")
            else:
                self.submit_move(text)
        self.out(self._render())
        self.out(self._result_text())
        return True

    # ----- subclass hooks -----
    def _render(self):
        raise NotImplementedError

    def _apply_move(self, text):
        """Validate and apply a move. Returns canonical notation or raises ValueError."""
        raise NotImplementedError

    def _undo_last(self):
        return False

    def _tip_text(self):
        return "该棋种不支持提示。"

    def _post_move_hint(self):
        return ""
