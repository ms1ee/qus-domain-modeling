"""Shared battle flow: state management, persistence, undo/forfeit and command loop."""
import time

CHECKPOINT_INTERVAL = 5


class BaseBattle:
    """Base class for two-player board games.

    Subclasses provide board rules via: render, parse_move, format_move,
    validate_move, apply_move, revert_move, check_result, after_move_message
    and show_tip.
    Side indexes: 1 = player1, 2 = player2.
    """

    GAME_TYPE = ""
    GAME_LABEL = ""
    SIDE_LABELS = {1: "玩家一", 2: "玩家二"}
    PARSE_ERROR = "输入格式错误"
    HELP_TEXT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = None
        self.current = 1
        self.moves = []
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False
        self._undo_stack = []
        self._undo_available = False
        self._unsaved = 0

    # ----- helpers -------------------------------------------------------
    def player_of(self, index):
        return self.player1 if index == 1 else self.player2

    def side_label(self, index):
        return self.SIDE_LABELS.get(index, "")

    def _log(self, content):
        entry = f"[{time.strftime('%H:%M:%S')}] {content}"
        self.operation_log.append(entry)
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, entry)

    # ----- lifecycle -----------------------------------------------------
    def start(self, game_id=None, start_time=None):
        """Create a battle record (new game) or attach to an existing one (restore)."""
        if game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
            self._log("对局开始")
        else:
            self.game_id = game_id
            self.start_time = start_time if start_time is not None else time.time()

    def replay(self, move_texts):
        """Re-apply stored moves (used when continuing a battle)."""
        for text in move_texts:
            params = self.parse_move(text)
            if params is None or not self.is_valid_move(params):
                raise ValueError(f"无法恢复走法: {text}")
            self._commit_move(params)
        self._undo_available = False
        self._log("从存档恢复对局")

    def _commit_move(self, params):
        """Apply a move, record it and switch side. Returns (mover, result)."""
        mover = self.current
        undo_info = self.apply_move(params)
        self._undo_stack.append(undo_info)
        self.moves.append(self.format_move(params))
        result = self.check_result(params, mover)
        self.current = 3 - mover
        self._undo_available = True
        return mover, result

    def checkpoint(self):
        """Save the active battle snapshot for recovery and flush move logs."""
        if self.game_id is None or self.finished:
            return
        self.db.save_active_game(
            self.game_id, self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
            " ".join(self.moves), self.start_time, self.current)
        self.db.flush_move_logs()
        self._unsaved = 0

    def undo_last(self):
        """Undo only the last move, and only once."""
        if self.finished:
            return False
        if not self.moves:
            print("当前没有可悔的棋步")
            return False
        if not self._undo_available:
            print("只能悔棋一次，且只能悔最后一步")
            return False
        info = self._undo_stack.pop()
        self.revert_move(info)
        self.moves.pop()
        self.current = 3 - self.current
        self._undo_available = False
        self._log("悔棋（撤销最后一步）")
        self.checkpoint()
        return True

    def forfeit(self):
        """Current player forfeits; the opponent wins."""
        if self.finished:
            return
        self._log(f"{self.player_of(self.current).name} 认输")
        self.finish(3 - self.current)

    def finish(self, winner_index):
        """Finish battle. winner_index: 1, 2, or 0/None for a draw."""
        if self.finished:
            return
        self.finished = True
        self.winner = self.player_of(winner_index) if winner_index in (1, 2) else None
        if self.winner is not None:
            self._log(f"对局结束，胜者: {self.winner.name}")
        else:
            self._log("对局结束，和棋")
        self.db.flush_move_logs()
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db.finish_game(self.game_id, winner_id, time.time(),
                            len(self.moves), " ".join(self.moves))
        self.render()
        if self.winner is not None:
            print(f"★ 对局结束，胜者: {self.winner.name}")
        else:
            print("★ 对局结束，和棋")

    def save_and_exit(self):
        """Suspend the battle so it can be continued later."""
        if self.finished or self.game_id is None:
            return
        self.checkpoint()
        self._log("中途退出，对局已保存")

    def show_log(self):
        print("---- 操作日志（最近10条）----")
        for entry in self.operation_log[-10:]:
            print(entry)

    def show_tip(self):
        print("本游戏暂不提供提示功能")

    # ----- command loop --------------------------------------------------
    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        print(f"\n===== {self.GAME_LABEL}: {self.player1.name} vs {self.player2.name} =====")
        print("输入 help 查看命令说明")
        while not self.finished:
            self.render()
            if self.moves:
                print(f"上一步: {self.moves[-1]}")
            line = input(f"{self.player_of(self.current).name}"
                         f"[{self.side_label(self.current)}] > ").strip()
            command = line.lower()
            if not command:
                continue
            if command == "exit":
                self.save_and_exit()
                print("对局已保存，可在主菜单选择'Continue Battle'继续")
                return "suspended"
            if command == "forfeit":
                self.forfeit()
                continue
            if command == "undo":
                self.undo_last()
                continue
            if command == "tip":
                self.show_tip()
                continue
            if command == "help":
                print(self.HELP_TEXT)
                continue
            if command == "log":
                self.show_log()
                continue
            params = self.parse_move(line)
            if params is None:
                print(self.PARSE_ERROR)
                continue
            error = self.validate_move(params)
            if error:
                print(error)
                continue
            mover, result = self._commit_move(params)
            self._unsaved += 1
            self.db.append_move_log(self.game_id, len(self.moves),
                                    self.player_of(mover).player_id, self.moves[-1])
            message = self.after_move_message(params, mover)
            if message:
                print(message)
            if result is not None:
                self.finish(result)
            elif self._unsaved >= CHECKPOINT_INTERVAL:
                self.checkpoint()
        return "finished"

    # ----- hooks for subclasses -------------------------------------------
    def render(self):
        raise NotImplementedError

    def parse_move(self, text):
        raise NotImplementedError

    def format_move(self, params):
        raise NotImplementedError

    def validate_move(self, params):
        """Return None if valid for the current side, otherwise an error message."""
        raise NotImplementedError

    def is_valid_move(self, params):
        return self.validate_move(params) is None

    def apply_move(self, params):
        """Apply move to the board, return undo information."""
        raise NotImplementedError

    def revert_move(self, info):
        raise NotImplementedError

    def check_result(self, params, mover):
        """Return winner index (1/2), 0 for draw, or None if the game continues."""
        return None

    def after_move_message(self, params, mover):
        return ""
