"""Common battle flow shared by all board games."""
import time

CHECKPOINT_INTERVAL = 5
QUIT_COMMANDS = ("q", "quit", "save", "退出", "保存")
UNDO_COMMANDS = ("u", "undo", "悔棋")
RESIGN_COMMANDS = ("r", "resign", "forfeit", "认输")
TIP_COMMANDS = ("t", "tip", "提示")
LOG_COMMANDS = ("l", "log", "日志")
HELP_COMMANDS = ("h", "help", "帮助")
HELP_TEXT = (
    "指令：直接输入走子坐标 | u=悔棋(仅上一步) | r=认输 | t=提示 | "
    "l=走法日志 | h=帮助 | q=保存并暂停对局"
)


class BaseGame:
    """Handles turn order, move history, undo, resign, persistence and the input loop.

    Subclasses implement the board-specific hooks.
    """

    GAME_TYPE = None
    GAME_NAME = "棋类对局"
    INPUT_HINT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.board = self._create_board()
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.current = 0
        self.history = []
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.can_undo = False

    # ----- hooks for subclasses -----
    def _create_board(self):
        raise NotImplementedError

    def _parse_move(self, text):
        raise NotImplementedError

    def _parse_token(self, token):
        raise NotImplementedError

    def _token(self, move):
        raise NotImplementedError

    def _is_valid_move_obj(self, move):
        raise NotImplementedError

    def _invalid_message(self, move):
        return "该走法不合法，请重新输入。"

    def _apply(self, move):
        raise NotImplementedError

    def _revert(self, move, undo_info):
        raise NotImplementedError

    def _check_end(self, move, mover):
        """Return None to continue, or (winner_index or None, reason)."""
        raise NotImplementedError

    def _extra_message(self, move):
        return ""

    def _side_text(self, index):
        return "先手方" if index == 0 else "后手方"

    def render(self):
        raise NotImplementedError

    def get_tip(self):
        return "本游戏暂不提供提示功能。"

    # ----- common helpers -----
    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def _name(self, index):
        return self.players[index].name

    def _tokens(self):
        return [entry["token"] for entry in self.history]

    def _now(self):
        return int(time.time())

    def _checkpoint(self):
        if self.game_id is None:
            return
        tokens = self._tokens()
        self.db.save_progress(self.game_id, len(tokens), " ".join(tokens))

    def _log(self, move_index, player_id, action, detail):
        if self.game_id is None:
            return
        self.db.append_log(self.game_id, move_index, player_id, action, detail, self._now())

    def start(self):
        if self.game_id is None:
            self.start_time = self._now()
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE,
                self.players[0].player_id,
                self.players[1].player_id,
                self.start_time,
            )
        return self.game_id

    def resume(self, game_id, start_time, tokens):
        """Rebuild an unfinished battle from its saved move sequence."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = self._create_board()
        self.history = []
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.can_undo = False
        for i, token in enumerate(tokens):
            self.current = i % 2
            move = self._parse_token(token)
            if move is None or not self._is_valid_move_obj(move):
                raise ValueError(f"第{i + 1}手 '{token}' 无法恢复")
            undo_info = self._apply(move)
            self.history.append(
                {"move": move, "token": token, "player": self.current, "undo": undo_info}
            )
        self.current = len(tokens) % 2
        return self

    def play_move(self, text):
        if self.finished:
            return False, "对局已结束。"
        move = self._parse_move(text)
        if move is None:
            return False, f"输入格式错误，请按坐标格式输入（{self.INPUT_HINT}）。"
        if not self._is_valid_move_obj(move):
            return False, self._invalid_message(move)
        self.start()
        mover = self.current
        token = self._token(move)
        undo_info = self._apply(move)
        self.history.append(
            {"move": move, "token": token, "player": mover, "undo": undo_info}
        )
        self.can_undo = True
        move_index = len(self.history)
        self._log(move_index, self.players[mover].player_id, "move", token)

        result = self._check_end(move, mover)
        if result is not None:
            winner, reason = result
            self._finish(winner, reason)
            if winner is None:
                return True, f"{self._name(mover)} 走子 {token}。对局结束：{reason}"
            return True, f"{self._name(mover)} 走子 {token}。对局结束：{reason}"

        self.current = 1 - mover
        extra = self._extra_message(move)
        if move_index % CHECKPOINT_INTERVAL == 0:
            self._checkpoint()
        return True, f"{self._name(mover)} 走子 {token}。{extra}".rstrip()

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history:
            return False, "当前没有可撤销的走法。"
        if not self.can_undo:
            return False, "只能撤销上一步走法。"
        entry = self.history.pop()
        self._revert(entry["move"], entry["undo"])
        self.current = entry["player"]
        self.can_undo = False
        self._log(len(self.history) + 1, self.players[entry["player"]].player_id,
                  "undo", entry["token"])
        self._checkpoint()
        return True, f"已撤销 {self._name(entry['player'])} 的走法 {entry['token']}。"

    def forfeit(self, player_index=None):
        if self.finished:
            return False, "对局已结束。"
        if player_index is None:
            player_index = self.current
        winner = 1 - player_index
        self._finish(winner, "认输")
        return True, f"{self._name(player_index)} 认输，{self._name(winner)} 获胜。"

    def _finish(self, winner, reason):
        self.start()
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self.end_time = self._now()
        winner_id = self.players[winner].player_id if winner is not None else None
        tokens = self._tokens()
        self.db.finish_game(self.game_id, winner_id, self.end_time,
                            len(tokens), " ".join(tokens))
        self._log(len(tokens), winner_id, "result", reason)

    def suspend(self):
        """Persist the current state so the battle can be continued later."""
        if not self.finished:
            self._checkpoint()

    def _format_log(self):
        if not self.history:
            return "暂无走法记录。"
        lines = []
        for i, entry in enumerate(self.history, 1):
            lines.append(f"{i:>3}. {self._name(entry['player'])}: {entry['token']}")
        return "\n".join(lines)

    def _result_text(self):
        if self.winner is None:
            return f"平局（{self.result_reason}）"
        return f"{self._name(self.winner)} 获胜（{self.result_reason}）"

    def run(self, input_func=input, output=print):
        output(f"对局开始：{self.GAME_NAME}  {self.players[0].name}(先手) vs "
               f"{self.players[1].name}(后手)")
        output(HELP_TEXT)
        while not self.finished:
            output(self.render())
            output(f"轮到 {self._side_text(self.current)}：{self._name(self.current)}")
            try:
                raw = input_func("请输入指令：")
            except (EOFError, KeyboardInterrupt):
                self.suspend()
                output("\n检测到中断，对局已保存，可通过【继续对局】恢复。")
                return "suspended"
            text = (raw or "").strip()
            cmd = text.lower()
            if not text:
                continue
            if cmd in QUIT_COMMANDS:
                self.suspend()
                output("对局已保存并暂停，可通过【继续对局】恢复。")
                return "suspended"
            if cmd in UNDO_COMMANDS:
                _, msg = self.undo()
            elif cmd in RESIGN_COMMANDS:
                _, msg = self.forfeit()
            elif cmd in TIP_COMMANDS:
                msg = self.get_tip()
            elif cmd in LOG_COMMANDS:
                msg = self._format_log()
            elif cmd in HELP_COMMANDS:
                msg = HELP_TEXT
            else:
                _, msg = self.play_move(text)
            output(msg)
        output(self.render())
        output(f"对局结束：{self._result_text()}")
        return "finished"
