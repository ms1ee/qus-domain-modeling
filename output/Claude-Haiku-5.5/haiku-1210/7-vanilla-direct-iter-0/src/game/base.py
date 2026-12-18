"""Shared battle loop, move history, undo, persistence and recovery for board games."""
import time

CACHE_INTERVAL = 5
HELP_TEXT = (
    "指令: <坐标> 落子 | undo 悔棋(仅上一步) | forfeit 认输 | tip 提示 | "
    "log 操作日志 | quit 保存并退出 | help 帮助"
)


class BaseBattle:
    """Base class for two-player board game battles.

    Subclasses implement reset_board, parse_input, apply_token, render and side_label.
    apply_token(token) validates and applies one move for the side to move
    (derived from len(self.moves)) and returns (ok, message, result) where
    result is None, "win" (the mover wins) or "draw".
    """

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.finished = False
        self.winner = None
        self.can_undo = False
        self.op_log = []

    # ----------------------------------------------------------- subclass hooks
    def reset_board(self):
        raise NotImplementedError

    def parse_input(self, text):
        raise NotImplementedError

    def apply_token(self, token):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def side_label(self, side):
        raise NotImplementedError

    def intro_text(self):
        return f"=== {self.GAME_NAME}对局 ===\n{HELP_TEXT}"

    def tip(self):
        return "当前棋种暂不提供提示功能。"

    # ------------------------------------------------------------------- state
    def current_side(self):
        """Side 1 (first player) moves on even move counts, side 2 on odd counts."""
        return 1 if len(self.moves) % 2 == 0 else 2

    def player_for_side(self, side):
        return self.player1 if side == 1 else self.player2

    def _log(self, text):
        self.op_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    def _rebuild(self, tokens):
        self.reset_board()
        self.moves = []
        for token in tokens:
            ok, message, _ = self.apply_token(token)
            if not ok:
                raise ValueError(f"走法 {token} 无法应用: {message}")
            self.moves.append(token)

    # --------------------------------------------------------------- lifecycle
    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self.finished = False
        self.winner = None
        self.can_undo = False
        self._rebuild([])
        self._log("新对局开始")

    def resume(self, game_id, start_time, moves):
        """Restore an unfinished game from its cached move list."""
        self.game_id = game_id
        self.start_time = start_time
        self.finished = False
        self.winner = None
        self._rebuild(list(moves))
        self.can_undo = False
        self._log(f"从存档恢复对局，已恢复 {len(self.moves)} 步")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            raise RuntimeError("对局尚未开始，请先调用 start_new() 或 resume()")
        print(self.intro_text())
        while not self.finished:
            print(self.render())
            side = self.current_side()
            print(f"第 {len(self.moves) + 1} 手 | 轮到 {self.side_label(side)} "
                  f"{self.player_for_side(side).name}")
            text = self._read_command()
            if not text:
                continue
            lowered = text.lower()
            if lowered in ("quit", "exit", "save", "q"):
                self.suspend()
                return "suspended"
            if lowered in ("help", "h"):
                print(HELP_TEXT)
                continue
            if lowered == "undo":
                self.undo()
                continue
            if lowered in ("forfeit", "resign"):
                self.forfeit()
                continue
            if lowered == "log":
                print("\n".join(self.op_log[-20:]) or "暂无操作日志。")
                continue
            if lowered in ("tip", "hint"):
                print(self.tip())
                continue
            token = self.parse_input(text)
            if token is None:
                print("输入无效：请按照坐标格式输入，或输入 help 查看指令。")
                continue
            self.make_move(token)
        return "finished"

    @staticmethod
    def _read_command():
        try:
            return input("请输入坐标或指令: ").strip()
        except (EOFError, KeyboardInterrupt):
            return "quit"

    def make_move(self, token):
        mover = self.player_for_side(self.current_side())
        ok, message, result = self.apply_token(token)
        if not ok:
            print(message)
            return
        self.moves.append(token)
        self.can_undo = True
        self._log(f"{mover.name} 落子 {token}")
        print(message)
        if len(self.moves) % CACHE_INTERVAL == 0:
            self.db.cache_moves(self.game_id, self.moves)
        if result == "win":
            self._finish(mover)
        elif result == "draw":
            self._finish(None)

    def undo(self):
        if not self.moves:
            print("当前没有可撤销的落子。")
            return
        if not self.can_undo:
            print("只能撤销上一步，且撤销后不能连续撤销。")
            return
        self._rebuild(self.moves[:-1])
        self.can_undo = False
        self._log("撤销上一步")
        print("已撤销上一步落子。")

    def forfeit(self):
        side = self.current_side()
        loser = self.player_for_side(side)
        winner = self.player_for_side(3 - side)
        self._log(f"{loser.name} 认输")
        print(f"{loser.name} 认输。")
        self._finish(winner)

    def suspend(self):
        self.db.cache_moves(self.game_id, self.moves)
        self._log("对局保存并退出")
        print(f"对局已保存（共 {len(self.moves)} 步），可通过“继续对局”恢复。")

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self.db.finish_game(
            self.game_id,
            winner.player_id if winner else None,
            int(time.time()),
            len(self.moves),
            self.moves,
        )
        if winner:
            self._log(f"对局结束，胜者: {winner.name}")
            print(f"对局结束！胜者：{winner.name}")
        else:
            self._log("对局结束，和棋")
            print("对局结束：和棋。")
