"""Shared battle flow: input loop, move commit, persistence and result handling."""
import time

QUIT_COMMANDS = ("quit", "exit", "save", "退出", "保存退出")
RESIGN_COMMANDS = ("resign", "forfeit", "认输")
HELP_COMMANDS = ("help", "?", "帮助")

RESULT_TEXT = {
    "five_in_row": "五连珠获胜",
    "checkmate": "将死获胜",
    "stalemate": "困毙获胜",
    "forfeit": "认输",
    "draw": "平局",
    "win": "胜利",
}


class BaseGame:
    """Common behaviour for two-player board games.

    Constructing a game does not start it or read input; call start() to run.
    """

    GAME_TYPE = None
    GAME_NAME = ""
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.move_history = []
        self.winner = None
        self.result_type = None
        self.finished = False
        self.suspended = False
        self._moves_since_flush = 0

    # ------------------------------------------------------------ state helpers
    def current_player(self):
        return self.player1 if len(self.move_history) % 2 == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    # ------------------------------------------------------- subclass hooks
    def render_text(self):
        raise NotImplementedError

    def render_board(self):
        print(self.render_text())

    def _apply_move(self, text):
        """Validate and apply a move; return canonical move text or None."""
        raise NotImplementedError

    def handle_move_input(self, text):
        raise NotImplementedError

    def handle_command(self, cmd):
        """Handle game specific commands; return True when handled."""
        return False

    def help_text(self):
        return "指令: 走法 | quit 保存退出 | resign 认输 | help 帮助"

    # ----------------------------------------------------------- lifecycle
    def resume(self, game_id, moves):
        """Restore an unfinished game by replaying its move list."""
        self.game_id = game_id
        self.move_history = []
        for text in moves:
            canonical = self._apply_move(text)
            if canonical is None:
                raise ValueError(f"对局记录恢复失败，非法走法：{text}")
            self.move_history.append(canonical)
        self._moves_since_flush = 0

    def start(self):
        if self.finished:
            return
        if self.game_id is None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                int(time.time()),
            )
            self.log_operation("start", f"{self.GAME_NAME}对局开始")
        print(f"=== {self.GAME_NAME}对局：{self.player1.name} vs {self.player2.name} ===")
        print(self.help_text())
        self.render_board()
        self._run_loop()

    def _run_loop(self):
        while not self.finished and not self.suspended:
            try:
                line = input(f"[{self.current_player().name}] 请输入走法或指令: ")
            except EOFError:
                line = "quit"
            except KeyboardInterrupt:
                print()
                line = "quit"
            self.handle_input(line)

    def handle_input(self, line):
        text = (line or "").strip()
        cmd = text.lower()
        if not cmd:
            return
        if cmd in QUIT_COMMANDS:
            self.suspend()
            return
        if cmd in RESIGN_COMMANDS:
            self.resign()
            return
        if cmd in HELP_COMMANDS:
            print(self.help_text())
            return
        if self.handle_command(cmd):
            return
        self.handle_move_input(text)

    def resign(self):
        if self.finished:
            return
        mover = self.current_player()
        self.log_operation("resign", "认输", mover)
        self._finish(self.opponent_of(mover), "forfeit")

    def suspend(self):
        """Save the unfinished game and leave the loop."""
        if self.finished:
            return
        self.suspended = True
        if self.game_id is not None:
            self.flush_moves(force=True)
            self.log_operation("suspend", "保存退出")
        print("对局已保存（未完成），可在主菜单选择'继续对局'恢复。")

    # ------------------------------------------------------------ persistence
    def _commit(self, canonical):
        self.move_history.append(canonical)
        self._moves_since_flush += 1
        self.flush_moves()

    def flush_moves(self, force=False):
        """Cache the move list to the database every FLUSH_INTERVAL moves (or when forced)."""
        if self.game_id is None:
            return
        if not force and self._moves_since_flush < self.FLUSH_INTERVAL:
            return
        self.db_manager.save_move_log(self.game_id, list(self.move_history))
        self._moves_since_flush = 0

    def log_operation(self, operation, detail="", player=None):
        if self.game_id is None:
            return
        self.db_manager.add_operation_log(
            self.game_id,
            int(time.time()),
            player.player_id if player is not None else None,
            operation,
            detail,
        )

    def _finish(self, winner, result_type):
        self.winner = winner
        self.result_type = result_type
        self.finished = True
        self.flush_moves(force=True)
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            int(time.time()),
            len(self.move_history),
            " ".join(self.move_history),
            result_type=result_type,
        )
        self.log_operation("finish", result_type, winner)
        winner_text = winner.name if winner is not None else "无"
        print(f"对局结束：{RESULT_TEXT.get(result_type, result_type)}，胜者：{winner_text}")
