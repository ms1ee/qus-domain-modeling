"""Shared battle flow used by all board games."""
import time


class BaseGame:
    """Common lifecycle: start/resume, move caching, finishing and the input loop."""

    GAME_TYPE = None
    FLUSH_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.operation_log = []
        self.current = 0
        self.finished = False
        self.winner_index = None
        self.quit_requested = False
        self.suspended = False
        self.message = ""
        self._unflushed = 0
        self.board = None

    @property
    def players(self):
        return (self.player1, self.player2)

    def current_player(self):
        return self.players[self.current]

    def _switch_turn(self):
        self.current = 1 - self.current

    def _board_style(self):
        return self.config.get_board_style()

    # ---------- lifecycle ----------
    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.config.set_last_unfinished_game_id(self.game_id)
        self.log_operation(f"battle {self.game_id} started")

    def resume(self, game_id, moves, start_time=None):
        """Rebuild an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.moves = []
        for text in moves:
            if not self._replay_move(text):
                self.message = f"恢复时忽略无效走法: {text}"
                break
        self.config.set_last_unfinished_game_id(game_id)
        self.log_operation("battle resumed")

    def _record_change(self):
        self._unflushed += 1
        if self._unflushed >= self.FLUSH_INTERVAL:
            self.flush()

    def flush(self):
        if self.game_id is None or self.finished:
            return
        self.db.save_progress(self.game_id, self.moves)
        self._unflushed = 0

    def log_operation(self, content):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {content}")
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, content)

    def finish(self, winner_index):
        """Finish the battle. winner_index None means a draw."""
        if self.finished:
            return
        self.finished = True
        self.winner_index = winner_index
        if winner_index is None:
            self.log_operation("battle ended in a draw")
        else:
            self.log_operation(f"battle won by {self.players[winner_index].name}")
        if self.game_id is not None:
            winner_id = self.players[winner_index].player_id if winner_index is not None else None
            self.db.finish_game(self.game_id, winner_id, int(time.time()), len(self.moves), self.moves)
            if self.config.get_last_unfinished_game_id() == self.game_id:
                self.config.set_last_unfinished_game_id(None)
        self._unflushed = 0

    def suspend(self):
        if self.finished:
            return
        self.suspended = True
        self.flush()
        if self.game_id is not None:
            self.config.set_last_unfinished_game_id(self.game_id)
            self.log_operation("battle suspended")

    # ---------- loop ----------
    def render(self):
        raise NotImplementedError

    def handle_input(self, text):
        raise NotImplementedError

    def _replay_move(self, text):
        raise NotImplementedError

    def run(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_new()
        try:
            while not self.finished:
                self.render()
                text = input("> ").strip()
                if not text:
                    continue
                self.handle_input(text)
                if self.quit_requested and not self.finished:
                    self.suspend()
                    print("对局已暂停并保存，可通过 Continue Battle 继续。")
                    return "suspended"
        except (KeyboardInterrupt, EOFError):
            print("\n对局被中断，进度已保存。")
            self.suspend()
            return "suspended"
        self.render()
        return "finished"
