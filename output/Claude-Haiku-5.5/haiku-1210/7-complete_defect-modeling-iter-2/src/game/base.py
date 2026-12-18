"""Shared battle engine: turn handling, command processing, persistence, undo and forfeit."""

import time

from data.cache import BattleCache

DRAW = "draw"


class BaseBattle:
    """Common behaviour for all board games. Subclasses implement the rule hooks."""

    GAME_TYPE = ""
    GAME_NAME = ""
    SIDE_NAMES = ("先手", "后手")
    MOVE_EXAMPLE = ""
    HELP_TEXT = "输入 undo 悔棋、forfeit 认输、exit 保存并退出"

    def __init__(self, player1, player2, db_manager, config_manager):
        if player1 is None or player2 is None:
            raise ValueError("two players are required")
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager

        interval = 5
        style = "standard"
        if config_manager is not None:
            try:
                interval = int(config_manager.get("cache_interval", 5))
            except (TypeError, ValueError):
                interval = 5
            style = config_manager.get_display_style()
        self.style = style
        self.cache = BattleCache(interval)

        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []
        self.side = 0
        self.finished = False
        self.suspended = False
        self.result = None
        self.winner = None
        self.can_undo = False
        self.message = ""
        self._init_board()

    # ------------------------------------------------------------ rule hooks
    def _init_board(self):
        raise NotImplementedError

    def reset_board(self):
        self._init_board()

    def parse_move(self, text):
        raise NotImplementedError

    def move_to_text(self, token):
        raise NotImplementedError

    def validate_move(self, token):
        raise NotImplementedError

    def make_move(self, token):
        raise NotImplementedError

    def check_game_over(self, token, mover):
        raise NotImplementedError

    def render_board(self):
        raise NotImplementedError

    def after_move_message(self, token):
        return ""

    def tip(self):
        return "当前游戏不提供提示功能"

    # --------------------------------------------------------------- helpers
    def current_player(self):
        return self.players[self.side]

    def player_for_side(self, side):
        return self.players[side]

    def status_text(self):
        last = self.moves[-1] if self.moves else "-"
        return (f"第 {len(self.moves)} 步 | 轮到：{self.current_player().name} "
                f"[{self.SIDE_NAMES[self.side]}] | 上一步：{last}")

    def result_text(self):
        if self.result == DRAW:
            return "对局结束：和棋"
        if self.winner is not None:
            return f"对局结束：胜者 {self.winner.name}"
        return "对局已结束"

    def snapshot_state(self):
        return {
            "game_type": self.GAME_TYPE,
            "player1_id": self.player1.player_id,
            "player2_id": self.player2.player_id,
            "start_time": self.start_time,
            "moves": list(self.moves),
        }

    def _save_snapshot(self):
        self.db.save_snapshot(self.game_id, self.snapshot_state())

    def _replay(self, texts):
        """Rebuild the board from scratch by replaying move texts."""
        self.reset_board()
        self.side = 0
        self.moves = []
        for text in texts:
            token = self.parse_move(text)
            if token is None:
                raise ValueError(f"非法走法记录：{text}")
            error = self.validate_move(token)
            if error:
                raise ValueError(f"第 {len(self.moves) + 1} 步无效：{error}")
            self.make_move(token)
            self.moves.append(self.move_to_text(token))
            self.side = 1 - self.side

    # ----------------------------------------------------------- lifecycle
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.db.add_operation_log(self.game_id, "start", "对局开始")
        self._save_snapshot()

    def restore(self, game_id, start_time, moves):
        """Resume a stored battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time
        self._replay(list(moves))
        self.can_undo = bool(self.moves)
        self.cache.flush()
        self.db.add_operation_log(game_id, "resume", f"从第 {len(self.moves)} 步恢复对局")

    def start_or_resume_snapshot(self):
        self._save_snapshot()

    def apply_move(self, text):
        """Try to play a move. Returns (accepted, message)."""
        if self.finished:
            return False, "对局已结束，无法继续落子"
        token = self.parse_move(text)
        if token is None:
            return False, f"走法格式错误，请重新输入（示例：{self.MOVE_EXAMPLE}）"
        error = self.validate_move(token)
        if error:
            return False, error

        mover = self.side
        self.make_move(token)
        self.moves.append(self.move_to_text(token))
        self.side = 1 - mover
        self.can_undo = True
        hint = self.after_move_message(token)
        outcome = self.check_game_over(token, mover)
        if outcome is not None:
            self._finish(outcome)
        elif self.cache.add_move():
            self._save_snapshot()
            self.cache.flush()
        return True, hint

    def undo(self):
        """Undo only the last move, and only once in a row."""
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if not self.moves:
            return False, "当前没有可以悔棋的走法"
        if not self.can_undo:
            return False, "只能悔棋最后一步，且连续只能悔一次"
        removed = self.moves[-1]
        self._replay(self.moves[:-1])
        self.can_undo = False
        self.cache.flush()
        self.db.add_operation_log(self.game_id, "undo", f"撤销走法 {removed}")
        self._save_snapshot()
        return True, f"已悔棋（撤销 {removed}）"

    def forfeit(self):
        if self.finished:
            return
        loser = self.current_player()
        self.db.add_operation_log(self.game_id, "forfeit", f"{loser.name} 认输")
        self._finish(1 - self.side)

    def suspend(self):
        """Save an unfinished battle so it can be continued later."""
        if self.finished or self.game_id is None:
            return
        self.suspended = True
        self._save_snapshot()
        self.cache.flush()
        self.db.add_operation_log(self.game_id, "suspend", f"保存未完成对局（第 {len(self.moves)} 步）")

    def _finish(self, result):
        self.finished = True
        self.result = result
        self.end_time = time.time()
        if result == DRAW:
            self.winner = None
        else:
            self.winner = self.players[result]
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db.finish_game(self.game_id, winner_id, self.end_time, len(self.moves), self.moves)
        self.db.delete_snapshot(self.game_id)
        detail = "和棋" if result == DRAW else f"胜者 {self.winner.name}"
        self.db.add_operation_log(self.game_id, "finish", f"对局结束：{detail}")

    # ------------------------------------------------------------ interaction
    def process_command(self, raw):
        text = (raw or "").strip()
        lowered = text.lower()
        if not text:
            self.message = "请输入走法或命令（输入 help 查看帮助）"
        elif lowered in ("undo", "悔棋"):
            _, self.message = self.undo()
        elif lowered in ("forfeit", "认输", "resign"):
            self.forfeit()
            self.message = f"{self.winner.name if self.winner else '双方'} 获胜"
        elif lowered in ("exit", "quit", "save", "退出", "保存退出"):
            self.suspend()
        elif lowered in ("help", "帮助", "?"):
            self.message = self.HELP_TEXT
        elif lowered in ("tip", "提示"):
            self.message = self.tip()
        else:
            accepted, msg = self.apply_move(text)
            self.message = msg if accepted else msg

    def play(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            raise RuntimeError("对局尚未开始")
        while not self.finished and not self.suspended:
            print()
            print(self.render_board())
            print(self.status_text())
            if self.message:
                print(self.message)
                self.message = ""
            prompt = f"{self.current_player().name}({self.SIDE_NAMES[self.side]})> "
            try:
                raw = input(prompt)
            except EOFError:
                raw = "exit"
            self.process_command(raw)
        if self.finished:
            print()
            print(self.render_board())
            print(self.result_text())
            return "finished"
        return "suspended"
