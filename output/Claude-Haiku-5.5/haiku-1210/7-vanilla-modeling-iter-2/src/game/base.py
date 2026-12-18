"""Shared battle lifecycle: start, resume, cache flushing, input loop and result handling."""
import time


class BaseBattle:
    GAME_TYPE = None
    CACHE_SIZE = 5
    PROMPT = "请输入指令: "

    def __init__(self, player1, player2, db_manager, config_manager=None, output=print):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.output = output
        self.display_style = self._read_style(config_manager)
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.status = "ready"          # ready -> in_progress -> finished
        self.winner = None
        self.forfeited = False
        self.end_reason = ""
        self.moves = []                # move notations in order
        self.flushed_count = 0         # moves already written to the database

    @staticmethod
    def _read_style(config):
        style = getattr(config, "display_style", "standard") if config is not None else "standard"
        return style if style in ("compact", "standard", "expanded") else "standard"

    # ----- hooks for subclasses -----
    def player_for_side(self, side):
        raise NotImplementedError

    def render_board(self):
        raise NotImplementedError

    def status_line(self):
        return ""

    def help_text(self):
        return "输入 exit 或 退出 可保存并返回大厅，help 或 帮助 查看指令。"

    def handle_command(self, lower, raw):
        raise NotImplementedError

    def _apply_notation(self, notation):
        raise NotImplementedError

    # ----- lifecycle -----
    def start(self):
        if self.status != "ready":
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self.status = "in_progress"
        self.log_operation("start", f"{self.player1.name} vs {self.player2.name}")

    def attach_record(self, game_id, start_time, notations):
        """Restore an unfinished battle by replaying its recorded moves."""
        if self.status != "ready":
            raise RuntimeError("对局已开始，无法恢复")
        self.game_id = game_id
        self.start_time = start_time
        self.status = "in_progress"
        for notation in notations:
            if not self._apply_notation(notation):
                raise ValueError(f"非法走法记录: {notation}")
            self.moves.append(notation)
        self.flushed_count = len(self.moves)
        self.log_operation("resume", f"恢复至第{len(self.moves)}手")

    def move_sequence_text(self):
        return " ".join(self.moves)

    def _record_move(self, notation):
        self.moves.append(notation)
        self.flush_cache()

    def flush_cache(self, force=False):
        """Write pending moves to the database every CACHE_SIZE moves."""
        if self.game_id is None:
            return
        pending = len(self.moves) - self.flushed_count
        if pending <= 0:
            return
        if force or pending >= self.CACHE_SIZE:
            self.db.update_game_progress(self.game_id, len(self.moves), self.move_sequence_text())
            self.flushed_count = len(self.moves)

    def save_progress(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.moves), self.move_sequence_text())
        self.flushed_count = len(self.moves)

    def log_operation(self, operation_type, detail=""):
        if self.game_id is None:
            return
        self.db.add_operation_log(self.game_id, operation_type, time.time(), detail)

    def finish_game(self, winner, forfeited=False):
        self.end_time = time.time()
        self.winner = winner
        self.forfeited = forfeited
        self.status = "finished"
        if self.game_id is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db.finish_game(self.game_id, winner_id, self.end_time,
                                len(self.moves), self.move_sequence_text())
            if forfeited:
                self.db.mark_forfeited(self.game_id)
            self.flushed_count = len(self.moves)
            self.log_operation("finish", self.end_reason or ("draw" if winner is None else "win"))

    def result_message(self):
        if self.winner is None:
            return "对局结束：和棋"
        text = f"对局结束：{self.winner.name} 获胜"
        if self.end_reason:
            text += f"（{self.end_reason}）"
        return text

    # ----- interaction -----
    def handle_input(self, text):
        raw = (text or "").strip()
        lower = raw.lower()
        if not raw:
            return "continue"
        if lower in ("exit", "quit", "退出", "保存退出"):
            self.output("对局已保存，返回大厅。")
            return "exit"
        if lower in ("help", "帮助", "?"):
            self.output(self.help_text())
            return "continue"
        return self.handle_command(lower, raw)

    def play(self, input_func=input):
        """Run the interactive loop until the battle finishes or the player exits."""
        if self.status == "ready":
            self.start()
        self.output(self.help_text())
        try:
            while self.status == "in_progress":
                self.output(self.render_board())
                self.output(self.status_line())
                try:
                    text = input_func(self.PROMPT)
                except (EOFError, KeyboardInterrupt):
                    text = "exit"
                if self.handle_input(text) == "exit":
                    break
            if self.status == "finished":
                self.output(self.render_board())
                self.output(self.result_message())
        finally:
            if self.status == "in_progress":
                self.save_progress()
                self.log_operation("suspend", "exited before the battle finished")
        return self.status
