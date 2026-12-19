"""Shared battle lifecycle: records, move cache, persistence and command loop."""

import time

FLUSH_INTERVAL = 5
QUIT_COMMANDS = ("quit", "exit", "q", "退出", "保存退出")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")
UNDO_COMMANDS = ("undo", "悔棋")
TIP_COMMANDS = ("tip", "提示")


class BaseBattle:
    """Common battle logic shared by Gomoku and Chinese Chess."""

    GAME_TYPE = ""
    TITLE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.current = 1
        self.finished = False
        self.winner = None
        self.result_text = ""
        self._pending = 0  # moves held in the cache but not yet flushed

    @property
    def players(self):
        return (self.player1, self.player2)

    def current_player(self):
        return self.players[self.current - 1]

    def _log(self, operation_type, detail=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, detail, time.time())

    # ----- lifecycle --------------------------------------------------------------
    def start(self):
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("START", f"{self.player1.name} vs {self.player2.name}")

    def restore(self, game_id, start_time, move_notations):
        """Rebuild an unfinished battle from its stored move sequence."""
        self.game_id = game_id
        self.start_time = float(start_time)
        self.moves = []
        self.current = 1
        self.finished = False
        for notation in move_notations:
            if not self.apply_notation(notation):
                raise ValueError(f"illegal move in stored record: {notation}")
        self._pending = 0
        self._log("RESUME", f"resumed after {len(self.moves)} moves")

    def record_move(self, notation):
        """Record a played move; the cache is flushed every FLUSH_INTERVAL moves."""
        self.moves.append(notation)
        self._pending += 1
        if self._pending >= FLUSH_INTERVAL:
            self.flush()

    def flush(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.moves), " ".join(self.moves))
        self._pending = 0

    def finish(self, winner_index, reason):
        """End the battle. winner_index is 1, 2, or None for a draw."""
        self.finished = True
        self.winner = winner_index
        if winner_index:
            winner_id = self.players[winner_index - 1].player_id
            self.result_text = f"{self.players[winner_index - 1].name} 获胜（{reason}）"
        else:
            winner_id = None
            self.result_text = f"平局（{reason}）"
        if self.game_id is not None:
            self.db.finish_game(self.game_id, winner_id, time.time(),
                                len(self.moves), " ".join(self.moves))
            self._log("FINISH", self.result_text)

    def forfeit(self):
        loser = self.current_player()
        self._log("FORFEIT", f"{loser.name} 认输")
        self.finish(3 - self.current, "认输")

    # ----- hooks for subclasses ----------------------------------------------------
    def render(self):
        raise NotImplementedError

    def prompt(self):
        return f"[{self.current_player().name}] 请输入走法: "

    def handle_input(self, text):
        raise NotImplementedError

    def apply_notation(self, notation):
        raise NotImplementedError

    def undo(self):
        print("当前对局不支持悔棋。")

    def show_tip(self):
        print("当前对局不提供提示功能。")

    # ----- command loop --------------------------------------------------------------
    def run(self):
        """Interactive loop. Returns 'finished' or 'paused'."""
        self.start()
        try:
            while not self.finished:
                print(self.render())
                try:
                    text = input(self.prompt()).strip()
                except EOFError:
                    text = "quit"
                if not text:
                    continue
                command = text.lower()
                if command in QUIT_COMMANDS:
                    self.flush()
                    print("对局已保存，可在“继续对局”中恢复。")
                    return "paused"
                if command in FORFEIT_COMMANDS:
                    self.forfeit()
                    continue
                if command in UNDO_COMMANDS:
                    self.undo()
                    continue
                if command in TIP_COMMANDS:
                    self.show_tip()
                    continue
                self.handle_input(text)
        except KeyboardInterrupt:
            self.flush()
            raise
        print(self.render())
        print(f"对局结束：{self.result_text}")
        return "finished"
