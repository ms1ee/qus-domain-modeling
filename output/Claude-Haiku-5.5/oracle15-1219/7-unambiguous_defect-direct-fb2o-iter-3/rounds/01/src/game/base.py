"""Shared battle flow used by every board game: lifecycle, undo, forfeit, persistence."""
import time

FLUSH_INTERVAL = 5
EXIT_COMMANDS = ("exit", "save", "quit", "menu")


class BaseGame:
    """Common state machine for two-player board games.

    Subclasses implement process_move, _apply_token, _revert_board,
    board_text, side_name and (optionally) hint.
    """

    GAME_TYPE = None
    SUPPORTS_HINT = False
    MOVE_HELP = "Enter a move."

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.current_index = 0  # 0 -> player1 to move
        self.move_tokens = []
        self.operation_log = []
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.can_undo = False

    # ----------------------------------------------------------- properties
    @property
    def current_player(self):
        return self.player1 if self.current_index == 0 else self.player2

    @property
    def opponent(self):
        return self.player2 if self.current_index == 0 else self.player1

    @property
    def total_moves(self):
        return len(self.move_tokens)

    def side_name(self, index):
        raise NotImplementedError

    def current_side_name(self):
        return self.side_name(self.current_index)

    def board_style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    # ------------------------------------------------------------ utilities
    def log(self, text):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {text}")

    def _switch_turn(self):
        self.current_index ^= 1

    def _sequence(self):
        return " ".join(self.move_tokens)

    def start(self):
        """Register the battle in the database (idempotent)."""
        if self.game_id is not None:
            return
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self.log("battle started")

    def flush(self):
        """Cache the move list in the database."""
        if self.game_id is not None and not self.finished:
            self.db.update_game_progress(self.game_id, self.total_moves, self._sequence())

    def suspend(self):
        """Save an unfinished battle so it can be continued later."""
        if self.game_id is not None and not self.finished:
            self.log("battle suspended")
            self.flush()

    def restore(self, tokens):
        """Replay a stored move list onto a fresh game."""
        for token in tokens:
            if not self._apply_token(token):
                raise ValueError(f"Cannot replay move '{token}'.")
            self.move_tokens.append(token)
            self._switch_turn()
        self.can_undo = False
        self.log(f"restored {len(tokens)} moves")

    def _commit_move(self, token):
        """Record a successfully played move (call before switching turns)."""
        self.move_tokens.append(token)
        self.can_undo = True
        self.log(f"move {self.total_moves}: {self.current_player.name} {token}")
        if self.total_moves % FLUSH_INTERVAL == 0:
            self.flush()

    def _finish(self, winner, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self.log(f"battle finished: {reason}")
        winner_id = winner.player_id if winner is not None else None
        if self.game_id is not None:
            self.db.finish_game(self.game_id, winner_id, int(time.time()),
                                self.total_moves, self._sequence())

    # --------------------------------------------------------------- actions
    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return "The battle is already over."
        if not self.move_tokens:
            return "No move to undo."
        if not self.can_undo:
            return "Only the last move can be undone."
        token = self.move_tokens.pop()
        self._revert_board()
        self._switch_turn()
        self.can_undo = False
        self.log(f"undo {token}")
        self.flush()
        return f"Undid move {token}."

    def forfeit(self):
        if self.finished:
            return "The battle is already over."
        loser = self.current_player
        winner = self.opponent
        reason = f"{loser.name} forfeited"
        self.log(reason)
        self._finish(winner, reason)
        return f"{loser.name} forfeited. {winner.name} wins."

    def handle_command(self, text):
        """Process one line of user input and return a feedback message."""
        cmd = text.strip().lower()
        if cmd == "":
            return ""
        if cmd == "undo":
            return self.undo()
        if cmd in ("forfeit", "giveup"):
            return self.forfeit()
        if cmd == "hint" and self.SUPPORTS_HINT:
            return self.hint()
        if cmd in ("help", "?"):
            return self.help_text()
        return self.process_move(text.strip())

    def help_text(self):
        lines = [f"Commands: {self.MOVE_HELP}", "  undo    - undo the last move",
                 "  forfeit - give up the battle",
                 "  exit    - save the battle and return to the main menu",
                 "  help    - show this help"]
        if self.SUPPORTS_HINT:
            lines.insert(2, "  hint    - minimax suggestion (endgame only)")
        return "\n".join(lines)

    def hint(self):
        return "Hints are not available for this game."

    # ----------------------------------------------------------- rendering
    def board_text(self):
        raise NotImplementedError

    def status_line(self):
        return (f"Move {self.total_moves + 1} | To move: {self.current_side_name()} "
                f"({self.current_player.name})")

    def render(self):
        return f"{self.board_text()}\n{self.status_line()}"

    def result_text(self):
        if self.winner is not None:
            return f"Winner: {self.winner.name} ({self.result_reason})."
        return f"Draw ({self.result_reason})."

    # ---------------------------------------------------------- main loop
    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        self.start()
        message = "Battle started. Type 'help' for commands."
        while not self.finished:
            print()
            print(self.render())
            if message:
                print(message)
            try:
                text = input(f"{self.current_player.name} [{self.current_side_name()}]> ")
            except EOFError:
                text = "exit"
            if text.strip().lower() in EXIT_COMMANDS:
                self.suspend()
                print("Battle saved. Returning to the main menu.")
                return "suspended"
            message = self.handle_command(text)
        print()
        print(self.render())
        print(f"Battle finished. {self.result_text()}")
        return "finished"

    # --------------------------------------------------- subclass hooks
    def process_move(self, text):
        raise NotImplementedError

    def _apply_token(self, token):
        raise NotImplementedError

    def _revert_board(self):
        raise NotImplementedError
