"""Shared battle loop, move commit/undo, progress caching and result recording."""
import time


class BaseGame:
    GAME_TYPE = None
    GAME_TITLE = "Battle"
    SIDE_LABELS = ("Player 1", "Player 2")
    SAVE_INTERVAL = 5
    HELP_TEXT = (
        "Commands: <move> | undo (last move only) | forfeit | log | help | quit (save & exit)"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = None
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.side = 0                 # 0 = player1 to move, 1 = player2 to move
        self.move_history = []        # canonical move notations
        self.record_history = []      # structured records used for undo/win checks
        self.last_move_record = None
        self.can_undo = False
        self.unsaved_moves = 0
        self.operation_log = []
        self.finished = False
        self.winner_index = None
        self.result_type = None

    # ----- helpers -----
    def display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def player_for_side(self, side):
        return self.player1 if side == 0 else self.player2

    def current_player(self):
        return self.player_for_side(self.side)

    def side_label(self):
        return self.SIDE_LABELS[self.side]

    def move_string(self):
        return " ".join(self.move_history)

    def _log(self, message):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append(f"[{stamp}] {message}")

    # ----- lifecycle -----
    def start(self):
        """Create the battle record in the database and begin logging."""
        if self.start_time is None:
            self.start_time = int(time.time())
        if self.db_manager is not None and self.game_id is None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
                self.start_time)
        self._log(f"Battle started: {self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, start_time, tokens):
        """Restore an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = int(start_time)
        self.load_moves(tokens)
        self._log("Battle resumed from saved record")

    def load_moves(self, tokens):
        for index, token in enumerate(tokens, start=1):
            if self.finished:
                raise ValueError("对局已结束，无法继续。")
            ok, message, notation, record = self._apply_move(token)
            if not ok:
                raise ValueError(f"第 {index} 步 '{token}' 无效：{message}")
            self._commit_move(notation, record)
            self._check_end(record)
        self.unsaved_moves = 0

    def flush_progress(self):
        """Cache the current move sequence to the database."""
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.save_progress(self.game_id, len(self.move_history),
                                          self.move_string())
        self.unsaved_moves = 0

    def suspend(self):
        """Save the unfinished battle so it can be continued later."""
        if not self.finished:
            self.flush_progress()
            self._log("Battle suspended and saved")

    def forfeit(self):
        if self.finished:
            return
        winner = 1 - self.side
        self._log(f"{self.current_player().name} forfeits")
        self._conclude(winner, "forfeit")

    # ----- moves -----
    def make_move(self, text):
        """Attempt a move. Returns (ok, message)."""
        if self.finished:
            return False, "对局已结束。"
        ok, message, notation, record = self._apply_move(text)
        if not ok:
            return False, message
        mover = self._commit_move(notation, record)
        self._log(f"{self.player_for_side(mover).name} played {notation}")
        if not self._check_end(record) and self.unsaved_moves >= self.SAVE_INTERVAL:
            self.flush_progress()
        return True, message

    def undo(self):
        """Undo only the most recent move. Returns (ok, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.can_undo or not self.move_history:
            return False, "只能撤销上一步棋。"
        notation = self.move_history.pop()
        record = self.record_history.pop()
        self._revert(record)
        self.side = record["side"]
        self.last_move_record = None
        self.can_undo = False
        self.flush_progress()
        self._log(f"Undo {notation}")
        return True, f"已撤销 {notation}"

    def _commit_move(self, notation, record):
        mover = self.side
        self.move_history.append(notation)
        self.record_history.append(record)
        self.last_move_record = record
        self.can_undo = True
        self.side = 1 - self.side
        self.unsaved_moves += 1
        return mover

    def _check_end(self, record):
        winner = self._winner_after_move(record)
        if winner is not None:
            self._conclude(winner, "win")
            return True
        if self._is_draw():
            self._conclude(None, "draw")
            return True
        return False

    def _conclude(self, winner, result):
        self.finished = True
        self.winner_index = winner
        self.result_type = result
        self.end_time = int(time.time())
        winner_id = self.player_for_side(winner).player_id if winner is not None else None
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.finish_game(self.game_id, winner_id, self.end_time,
                                        len(self.move_history), self.move_string(), result)
        if winner is None:
            self._log("Battle ended in a draw")
        else:
            self._log(f"Battle ended: {self.player_for_side(winner).name} wins ({result})")

    def result_message(self):
        if self.winner_index is None:
            return "Result: draw."
        winner = self.player_for_side(self.winner_index)
        return f"Result: {winner.name} wins ({self.result_type})."

    # ----- battle loop -----
    def show_log(self):
        for entry in self.operation_log[-20:]:
            print(entry)

    def handle_command(self, command):
        """Hook for game-specific commands. Return True if handled."""
        return False

    def render(self):
        raise NotImplementedError

    def run(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.start_time is None:
            self.start()
        print(f"\n=== {self.GAME_TITLE}: {self.player1.name} vs {self.player2.name} ===")
        print(self.HELP_TEXT)
        while not self.finished:
            self.render()
            print(f"Turn: {self.current_player().name} ({self.side_label()})")
            try:
                raw = input("> ").strip()
            except EOFError:
                raw = "quit"
            if not raw:
                continue
            command = raw.lower()
            if command in ("quit", "exit", "q", "save"):
                self.suspend()
                print("对局已保存，可通过 Continue Battle 继续。")
                return "suspended"
            if command in ("forfeit", "resign"):
                answer = input("Confirm forfeit? (y/n): ").strip().lower()
                if answer == "y":
                    self.forfeit()
                    print(self.result_message())
                continue
            if command == "undo":
                _, message = self.undo()
            elif command == "help":
                print(self.HELP_TEXT)
                continue
            elif command == "log":
                self.show_log()
                continue
            elif self.handle_command(command):
                continue
            else:
                _, message = self.make_move(raw)
            print(message)
        self.render()
        print(self.result_message())
        return "finished"
