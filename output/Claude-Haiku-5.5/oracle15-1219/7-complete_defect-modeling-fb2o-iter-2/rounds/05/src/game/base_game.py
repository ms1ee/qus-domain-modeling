"""Shared battle-session logic for board games (persistence, undo, suspend, recovery)."""
import time

from data.move_cache import MoveCache


class BaseGame:
    GAME_TYPE = ""
    P1_COLOR = ""
    P2_COLOR = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.move_cache = None
        self.move_records = []  # list of (move_no, coordinate, color)
        self.start_time = None
        self.end_time = None
        self.winner = None
        self.finished = False
        self.board = self._create_board()

    # ----- hooks for subclasses ----------------------------------------
    def _create_board(self):
        raise NotImplementedError

    def _apply_coordinate(self, coordinate, color):
        """Applies a stored move silently. Returns False if the move is invalid."""
        raise NotImplementedError

    def _play(self):
        raise NotImplementedError

    # ----- player / turn helpers ---------------------------------------
    def current_player(self):
        return self.player1 if len(self.move_records) % 2 == 0 else self.player2

    def current_color(self):
        return self.P1_COLOR if len(self.move_records) % 2 == 0 else self.P2_COLOR

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _show_board(self):
        print(self.board.render(self.config_manager.get_display_style()))

    # ----- session lifecycle -------------------------------------------
    def start_new(self):
        now = int(time.time())
        self.start_time = now
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, now
        )
        self.move_cache = MoveCache(self.db_manager, self.game_id)
        self._log("start_battle")

    def resume(self, game_id, records, start_time=None):
        """Restores an unfinished battle by replaying stored moves."""
        self.game_id = game_id
        self.start_time = start_time or int(time.time())
        self.move_cache = MoveCache(self.db_manager, game_id)
        for record in records:
            coordinate = record["coordinate"]
            color = record["color"]
            if not self._apply_coordinate(coordinate, color):
                raise ValueError(f"cannot replay move {record['move_no']} of game {game_id}")
            self.move_records.append((record["move_no"], coordinate, color))
        self._log("resume_battle")

    def run(self):
        """Runs the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_new()
        try:
            return self._play()
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，对局已自动保存。")
            self.suspend()
            return "suspended"
        finally:
            if self.move_cache is not None and not self.finished:
                self.move_cache.flush()

    def suspend(self):
        if self.game_id is None or self.finished:
            return
        self.move_cache.flush()
        self._log("suspend_battle")
        self.config_manager.set_last_exit_state(f"{self.GAME_TYPE}:{self.game_id}")

    # ----- recording -----------------------------------------------------
    def _log(self, action):
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, action, int(time.time()))

    def _record_move(self, coordinate, color):
        move_no = len(self.move_records) + 1
        self.move_records.append((move_no, coordinate, color))
        self.move_cache.add_move(move_no, coordinate, color)

    def _undo_record(self):
        if not self.move_records:
            return None
        entry = self.move_records.pop()
        self.move_cache.undo_last()
        return entry

    def _finish_battle(self, winner):
        self.move_cache.flush()
        self.end_time = int(time.time())
        self.winner = winner
        self.finished = True
        sequence = " ".join(coordinate for _, coordinate, _ in self.move_records)
        winner_id = winner.player_id if winner is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, self.end_time, len(self.move_records), sequence
        )
        self._log("finish_battle")
        if self.config_manager.get_last_exit_state() == f"{self.GAME_TYPE}:{self.game_id}":
            self.config_manager.set_last_exit_state("")
        return winner
