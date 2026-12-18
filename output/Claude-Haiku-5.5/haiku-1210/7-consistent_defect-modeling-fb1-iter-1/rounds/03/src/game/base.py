"""Shared battle flow: state, move caching, persistence and the interactive loop."""
import time

EXIT_COMMANDS = ("exit", "退出", "quit", "save")
HELP_COMMANDS = ("help", "帮助", "?")
FORFEIT_COMMANDS = ("forfeit", "认输")
TIP_COMMANDS = ("tip", "提示")
UNDO_COMMANDS = ("undo", "悔棋")


class BaseGame:
    """Common state and workflow for two-player board games."""

    GAME_TYPE = ""
    GAME_NAME = ""
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.move_tokens = []
        self.pending_tokens = []
        self.operation_log = []
        self.finished = False
        self.winner = None
        self.result_text = ""
        self.input_func = input
        self.output_func = print

    # ------------------------------------------------------------ properties
    @property
    def current_side(self):
        """0 = player1 (black / red), 1 = player2 (white / black)."""
        return len(self.move_tokens) % 2

    @property
    def current_player(self):
        return self.players[self.current_side]

    @property
    def move_count(self):
        return len(self.move_tokens)

    @property
    def display_style(self):
        style = getattr(self.config_manager, "display_style", "standard")
        return style if style in ("compact", "standard", "expanded") else "standard"

    # ------------------------------------------------------------- lifecycle
    def start(self):
        """Create the database record for this battle (does not read input)."""
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        if self.config_manager is not None:
            self.config_manager.set_unfinished_battle_id(str(self.game_id))
        self.log_operation(
            "start", "开始对局 %s: %s vs %s" % (self.GAME_NAME, self.player1.name, self.player2.name)
        )

    def resume(self, record):
        """Restore an unfinished battle from its database record by replaying its moves."""
        if self.game_id is not None:
            return
        self.game_id = record["game_id"]
        self.start_time = record.get("start_time")
        tokens = (record.get("move_sequence") or "").split()
        for token in tokens:
            error = self._apply_token(token)
            if error:
                self.output_func("恢复时跳过无效走法 %s: %s" % (token, error))
                break
            self.move_tokens.append(token)
        if self.config_manager is not None:
            self.config_manager.set_unfinished_battle_id(str(self.game_id))
        self.flush()
        self.log_operation("resume", "恢复对局，已加载 %d 手" % len(self.move_tokens))

    def flush(self):
        """Write cached moves to the database (called every FLUSH_INTERVAL moves)."""
        if self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(
            self.game_id, len(self.move_tokens), " ".join(self.move_tokens)
        )
        self.pending_tokens = []

    def _record_token(self, token):
        self.move_tokens.append(token)
        self.pending_tokens.append(token)
        if len(self.pending_tokens) >= self.FLUSH_INTERVAL:
            self.flush()

    def log_operation(self, operation_type, description):
        timestamp = time.time()
        self.operation_log.append({
            "type": operation_type,
            "description": description,
            "timestamp": timestamp,
        })
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type, description, timestamp)

    def _finish(self, winner_index, reason=""):
        self.end_time = time.time()
        winner = self.players[winner_index] if winner_index is not None else None
        self.winner = winner
        if winner is None:
            self.result_text = "平局" if not reason else reason
        else:
            self.result_text = "%s 胜（%s）" % (winner.name, reason) if reason else "%s 胜" % winner.name
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner else None,
            self.end_time,
            len(self.move_tokens),
            " ".join(self.move_tokens),
        )
        self.pending_tokens = []
        self.finished = True
        self.log_operation("finish", self.result_text)
        if self.config_manager is not None:
            self.config_manager.clear_unfinished_battle_id(self.game_id)

    def suspend(self):
        """Save progress and leave the battle unfinished (recoverable later)."""
        if self.finished:
            return
        self.flush()
        self.log_operation("suspend", "保存进度并退出对局")

    def forfeit(self):
        if self.finished:
            return
        if self.game_id is None:
            self.start()
        loser = self.current_side
        self.log_operation("forfeit", "%s 认输" % self.players[loser].name)
        self._finish(1 - loser, "认输")

    # ------------------------------------------------------------ move flow
    def play_move(self, text):
        """Validate, apply and record one move typed by the player. Returns True on success."""
        if self.finished:
            return False
        if self.game_id is None:
            self.start()
        token = self._parse_move(text)
        if token is None:
            self.output_func("输入格式错误，请重新输入。")
            return False
        error = self._apply_token(token)
        if error:
            self.output_func(error)
            return False
        self._record_token(token)
        self._after_move(token)
        return True

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        self.start()
        while not self.finished:
            self.render()
            try:
                line = self.input_func(self.prompt_text())
            except (EOFError, KeyboardInterrupt):
                self.output_func("")
                self.suspend()
                return "suspended"
            command = (line or "").strip()
            if not command:
                continue
            lowered = command.lower()
            if lowered in EXIT_COMMANDS:
                self.suspend()
                return "suspended"
            if lowered in HELP_COMMANDS:
                self.output_func(self.help_text())
                continue
            if lowered in FORFEIT_COMMANDS:
                self.forfeit()
                continue
            if lowered in TIP_COMMANDS:
                self.show_tip()
                continue
            if lowered in UNDO_COMMANDS:
                self.undo_last_move()
                continue
            self.play_move(command)
        self.render()
        self.output_func("对局结束：%s" % self.result_text)
        return "finished"

    # --------------------------------------------------- subclass interface
    def _parse_move(self, text):
        """Return a canonical move token, or None if the text is malformed."""
        raise NotImplementedError

    def _apply_token(self, token):
        """Apply a canonical token to the board. Return an error message or None."""
        raise NotImplementedError

    def _after_move(self, token):
        """Check end-of-game conditions after a recorded move."""
        return None

    def render(self):
        raise NotImplementedError

    def prompt_text(self):
        return "请输入命令: "

    def help_text(self):
        return "输入 exit/退出 保存并返回主菜单，forfeit/认输 投降。"

    def show_tip(self):
        self.output_func("本游戏不支持提示功能。")

    def undo_last_move(self):
        self.output_func("本游戏不支持悔棋。")
        return False
