"""Shared battle loop, undo, forfeit, persistence and logging for board games."""
import time

HELP_TEXT = """可用命令：
  走法           五子棋输入坐标，如 H8；中国象棋输入起止格，如 B7-B2
                 （象棋列 A-I，行 0-9，0 为黑方底线）
  undo / 悔棋    悔棋（只能悔最后一步）
  forfeit / 认输 认输
  tip / 提示     提示（仅中国象棋，极小化极大搜索）
  log / 日志     查看本局操作日志
  help / 帮助    显示帮助
  exit / 退出    保存并退出，对局可在【继续对局】中恢复"""


class BaseGame:
    """Base class for two-player board games."""

    GAME_TYPE = ""
    TITLE = ""
    SIDE_NAMES = ("", "")
    CHECKPOINT_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = self.create_board()
        self.side = 0  # 0 -> player1, 1 -> player2
        self.moves = []  # move tokens in order
        self.game_id = None
        self.start_time = None
        self.status = "idle"
        self.winner_id = None
        self._snapshot = None  # (board snapshot, side, move count) before the last move
        self._unsaved_moves = 0

    # ----- hooks for subclasses -----
    def create_board(self):
        raise NotImplementedError

    def parse_move(self, text):
        raise NotImplementedError

    def is_legal(self, move):
        raise NotImplementedError

    def apply_move(self, move, mover):
        raise NotImplementedError

    def move_to_token(self, move):
        raise NotImplementedError

    def check_end(self, move, mover):
        """Return None to continue, or (winner_side or None, reason)."""
        raise NotImplementedError

    def warnings_after_move(self, move, mover):
        return []

    def show_tip(self):
        print("本游戏不提供提示功能。")

    # ----- lifecycle -----
    def player_of_side(self, side):
        return self.player1 if side == 0 else self.player2

    def current_player(self):
        return self.player_of_side(self.side)

    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.status = "in_progress"
        self._log("start", f"{self.player1.name} vs {self.player2.name}")

    def attach(self, game_id, start_time):
        """Attach to an existing unfinished game record (recovery)."""
        self.game_id = game_id
        self.start_time = start_time
        self.status = "in_progress"

    def restore(self, tokens):
        """Replay saved move tokens to rebuild the position."""
        for token in tokens:
            move = self.parse_move(token)
            if move is None or not self.is_legal(move):
                raise ValueError(f"无法恢复的走法: {token}")
            self._make_move(move)
        self._unsaved_moves = 0

    def _make_move(self, move):
        mover = self.side
        self._snapshot = (self.board.snapshot(), self.side, len(self.moves))
        self.apply_move(move, mover)
        self.moves.append(self.move_to_token(move))
        self.side = 1 - mover
        return mover

    def _save_progress(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.moves), ";".join(self.moves))
        self._unsaved_moves = 0

    def _maybe_checkpoint(self):
        self._unsaved_moves += 1
        if self._unsaved_moves >= self.CHECKPOINT_INTERVAL:
            self._save_progress()

    def _log(self, action, detail=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, action, detail, int(time.time()))

    def undo(self):
        """Undo only the last move."""
        if self._snapshot is None:
            print("当前没有可以悔的棋（只能悔最后一步）。")
            return False
        board_snapshot, side, count = self._snapshot
        undone = self.moves[-1] if self.moves else ""
        self.board.restore(board_snapshot)
        self.side = side
        self.moves = self.moves[:count]
        self._snapshot = None
        self._log("undo", undone)
        self._save_progress()
        print(f"已悔棋：{undone}")
        return True

    def suspend(self):
        if self.status == "in_progress":
            self._save_progress()
            self._log("suspend", f"moves={len(self.moves)}")

    def finish(self, winner_side, reason):
        winner_id = None if winner_side is None else self.player_of_side(winner_side).player_id
        end_time = int(time.time())
        self.db.finish_game(self.game_id, winner_id, end_time, len(self.moves), ";".join(self.moves))
        self.status = "finished"
        self.winner_id = winner_id
        self._log("finish", reason)
        if winner_side is None:
            print(f"对局结束：平局（{reason}）。")
        else:
            print(f"对局结束：{self.player_of_side(winner_side).name} 获胜！（{reason}）")

    def _print_logs(self):
        if self.game_id is None:
            print("对局尚未开始。")
            return
        logs = self.db.get_operation_logs(self.game_id)[-20:]
        if not logs:
            print("暂无操作日志。")
            return
        for entry in logs:
            stamp = time.strftime("%H:%M:%S", time.localtime(entry["timestamp"]))
            print(f"  {stamp} {entry['action']} {entry['detail'] or ''}")

    # ----- display -----
    def render(self):
        style = self.config.get_board_style() if self.config is not None else "standard"
        print("")
        print(f"【{self.TITLE}】{self.player1.name}（{self.SIDE_NAMES[0]}）"
              f" vs {self.player2.name}（{self.SIDE_NAMES[1]}）")
        for line in self.board.render_lines(style):
            print(line)
        print(f"第 {len(self.moves) + 1} 手 | 轮到：{self.current_player().name}"
              f"（{self.SIDE_NAMES[self.side]}）")

    # ----- main loop -----
    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        self.status = "in_progress"
        print(HELP_TEXT)
        while True:
            self.render()
            try:
                text = input("请输入走法或命令> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                print("对局已保存，可在【继续对局】中恢复。")
                return "suspended"
            if not text:
                continue
            command = text.lower()
            if command in ("exit", "退出", "保存退出"):
                self.suspend()
                print("对局已保存，可在【继续对局】中恢复。")
                return "suspended"
            if command in ("undo", "悔棋"):
                self.undo()
                continue
            if command in ("forfeit", "认输"):
                self._log("forfeit", f"side={self.SIDE_NAMES[self.side]}")
                self.finish(1 - self.side, "认输")
                return "finished"
            if command in ("help", "帮助", "?"):
                print(HELP_TEXT)
                continue
            if command in ("tip", "提示"):
                self.show_tip()
                continue
            if command in ("log", "日志"):
                self._print_logs()
                continue
            move = self.parse_move(text)
            if move is None:
                print("输入格式错误，请按示例输入（如 H8 或 B7-B2）。")
                continue
            if not self.is_legal(move):
                print("非法走法：该位置不可落子或违反走子规则。")
                continue
            mover = self._make_move(move)
            self._log("move", self.moves[-1])
            for message in self.warnings_after_move(move, mover):
                print(message)
            outcome = self.check_end(move, mover)
            if outcome is not None:
                winner_side, reason = outcome
                self.finish(winner_side, reason)
                return "finished"
            self._maybe_checkpoint()
