"""Battle data recorder: cached move logging, game persistence and crash-recovery state."""
import time


class BattleRecorder:
    CACHE_SIZE = 5

    def __init__(self, db_manager, config_manager, game_type, player1, player2):
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_type = game_type
        self.player1 = player1
        self.player2 = player2
        self.game_id = None
        self.start_time = None
        self.moves = []
        self._pending = []

    def start(self, game_id=None, start_time=None):
        """Create the battle record (or attach to an existing one when resuming)."""
        if start_time is None:
            start_time = int(time.time())
        self.start_time = int(start_time)
        if game_id is None:
            game_id = self.db_manager.create_game_record(
                self.game_type, self.player1.player_id,
                self.player2.player_id, self.start_time)
        self.game_id = game_id
        self.save_state()

    def load_moves(self, moves):
        """Replace the in-memory move list, e.g. when restoring an interrupted battle."""
        self.moves = list(moves)
        self._pending = []
        if self.game_id is not None:
            now = int(time.time())
            self.db_manager.delete_game_log(self.game_id, 1)
            for index, text in enumerate(self.moves):
                player = self.player1 if index % 2 == 0 else self.player2
                self._pending.append((index + 1, player.player_id, text, now))
            self.flush()

    def record_move(self, move_text, player_id):
        self.moves.append(move_text)
        self._pending.append((len(self.moves), player_id, move_text, int(time.time())))
        if len(self._pending) >= self.CACHE_SIZE:
            self.flush()
        self.save_state()

    def flush(self):
        if self.game_id is None or not self._pending:
            return
        self.db_manager.append_game_logs(self.game_id, self._pending)
        self._pending = []

    def undo_last(self):
        if not self.moves:
            return False
        move_no = len(self.moves)
        self.moves.pop()
        if self._pending and self._pending[-1][0] == move_no:
            self._pending.pop()
        elif self.game_id is not None:
            self.db_manager.delete_game_log(self.game_id, move_no)
        self.save_state()
        return True

    def save_state(self):
        """Persist the unfinished battle so it can be recovered after an abnormal exit."""
        if self.config_manager is None or self.game_id is None:
            return
        self.config_manager.set_unfinished_battle({
            "game_id": self.game_id,
            "game_type": self.game_type,
            "player1_id": self.player1.player_id,
            "player2_id": self.player2.player_id,
            "start_time": self.start_time,
            "moves": list(self.moves),
        })

    def finish(self, winner_id, result_type=None):
        if self.game_id is None:
            return
        self.flush()
        end_time = int(time.time())
        self.db_manager.finish_game(self.game_id, winner_id, end_time,
                                    len(self.moves), list(self.moves), result_type)
        if self.config_manager is not None:
            self.config_manager.clear_unfinished_battle()
