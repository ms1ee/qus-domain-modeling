"""Common battle flow shared by Gomoku and Chinese Chess."""

import time

from game.recorder import BattleRecorder


class BaseGame:
    """Base class: lifecycle, input loop, persistence hooks."""

    GAME_TYPE = ""
    GAME_NAME = ""
    PROMPT = "> "

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.recorder = None
        self.tokens = []
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.suspended = False
        self.winner = None
        self.board = None

    # ----- player helpers -----
    def current_player(self):
        return self.player1 if len(self.tokens) % 2 == 0 else self.player2

    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _style(self):
        return self.config_manager.get_display_style()

    # ----- lifecycle -----
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.recorder = BattleRecorder(self.db_manager, self.game_id)
        self.log_operation("start", f"{self.GAME_NAME}对局开始: {self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, start_time, tokens):
        """Restore an unfinished battle by replaying its stored moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.recorder = BattleRecorder(self.db_manager, game_id)
        restored = 0
        for token in tokens:
            if not self.apply_token(token):
                break
            restored += 1
        self.recorder.tokens = list(self.tokens)
        self.log_operation("resume", f"从第{restored}步恢复对局")

    def log_operation(self, operation_type, description):
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type, description)

    def suspend(self):
        """Save progress and leave the battle unfinished (it can be continued later)."""
        if self.finished:
            return
        if self.recorder is not None:
            self.recorder.flush()
        self.suspended = True
        self.log_operation("suspend", "对局暂存，可在继续对局中恢复")

    def finish(self, winner, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.end_time = time.time()
        winner_id = winner.player_id if winner is not None else None
        self.recorder.finish(winner_id, self.end_time)
        self.log_operation("finish", reason)
        print(f"\n对局结束: {reason}")
        if winner is not None:
            print(f"胜者: {winner.name}")
        else:
            print("结果: 平局")

    # ----- interaction -----
    def play(self):
        """Run the interactive loop until the battle ends or is suspended."""
        if self.game_id is None:
            self.start_new()
        print(f"\n=== {self.GAME_NAME}对局: {self.player1.name} vs {self.player2.name} ===")
        try:
            while not self.finished and not self.suspended:
                self.show_board()
                text = input(self.PROMPT).strip()
                if text:
                    self.handle_input(text)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，已保存最近一次缓存的对局数据。")
            self.suspend()
        if self.suspended and not self.finished:
            print("对局已保存，可通过“继续对局”恢复。")
        return self.winner

    def show_board(self):
        print()
        print(self.render_board())
        print(self.turn_description())

    # ----- hooks for subclasses -----
    def render_board(self):
        raise NotImplementedError

    def turn_description(self):
        raise NotImplementedError

    def handle_input(self, text):
        raise NotImplementedError

    def apply_token(self, token):
        """Replay one stored move without recording. Returns True when applied."""
        raise NotImplementedError
