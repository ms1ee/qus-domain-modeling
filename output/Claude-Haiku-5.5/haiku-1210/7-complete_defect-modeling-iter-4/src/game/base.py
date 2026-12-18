"""Shared battle flow for board games: session persistence, move caching,
undo, forfeit, outcome handling and the interactive input loop."""
import time

DRAW = "draw"
CACHE_BATCH_SIZE = 5
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


class MoveRecord:
    """A move played in the current battle."""

    def __init__(self, number, coordinate, side_index, player_id, timestamp, undo_data):
        self.number = number
        self.coordinate = coordinate
        self.side_index = side_index
        self.player_id = player_id
        self.timestamp = timestamp
        self.undo_data = undo_data


class MoveCache:
    """Buffers moves and flushes them to the database every batch_size moves."""

    def __init__(self, batch_size=CACHE_BATCH_SIZE):
        self.batch_size = batch_size
        self.pending = []
        self.last_flush_move_number = 0

    def add(self, record):
        self.pending.append(record)

    def should_flush(self):
        return len(self.pending) >= self.batch_size

    def remove(self, number):
        if self.pending and self.pending[-1].number == number:
            return self.pending.pop()
        return None

    def take_all(self):
        items = self.pending
        self.pending = []
        if items:
            self.last_flush_move_number = items[-1].number
        return items


def render_board_text(cell_rows, row_labels, col_labels, style="standard",
                      river_after=None, river_text=""):
    sep = SEPARATORS.get(style, " ")
    width = max(len(str(label)) for label in row_labels)
    prefix = " " * (width + 1)
    lines = [prefix + sep.join(col_labels)]
    for idx, (cells, label) in enumerate(zip(cell_rows, row_labels)):
        lines.append(str(label).rjust(width) + " " + sep.join(cells))
        if river_after is not None and idx == river_after:
            lines.append(prefix + river_text)
    return "\n".join(lines)


def confirm(prompt):
    return input(prompt).strip().lower() in ("y", "yes")


class BaseGame:
    GAME_TYPE = ""
    SIDE_LABELS = ("Player 1", "Player 2")
    MOVE_HINT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.board = None
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.history = []
        self.cache = MoveCache(CACHE_BATCH_SIZE)
        self.current_index = 0
        self.can_undo = False
        self.finished = False
        self.winner_index = None
        self.is_draw = False
        self.forfeited = False

    # ------------------------------------------------------------ session
    def start_session(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.db.log_operation(self.game_id, "start",
                              f"{self.player1.name} vs {self.player2.name}", self.start_time)

    def restore_session(self, game_id, start_time, moves):
        """Rebuild an unfinished battle from stored moves (no new rows are written
        unless the battle is found to be already decided)."""
        self.game_id = game_id
        self.start_time = start_time
        self.history = []
        self.current_index = 0
        for row in moves:
            try:
                coord, undo = self._apply_coordinate(row["coordinate"])
            except ValueError as exc:
                raise ValueError(f"第 {len(self.history) + 1} 步无法恢复：{exc}") from exc
            rec = MoveRecord(len(self.history) + 1, coord, self.current_index,
                             row["player_id"], row["timestamp"], undo)
            self.history.append(rec)
            self.current_index = 1 - self.current_index
        self.cache.last_flush_move_number = len(self.history)
        self.can_undo = False
        if self.history:
            outcome = self._check_outcome(self.history[-1])
            if outcome is not None:
                self._conclude(outcome)

    def _append_record(self, coord, undo):
        player = self.players[self.current_index]
        rec = MoveRecord(len(self.history) + 1, coord, self.current_index,
                         player.player_id, time.time(), undo)
        self.history.append(rec)
        self.cache.add(rec)
        self.current_index = 1 - self.current_index
        self.can_undo = True
        if self.cache.should_flush():
            self.flush_cache()
        return rec

    def flush_cache(self):
        items = self.cache.take_all()
        if items and self.game_id is not None:
            self.db.save_moves(
                self.game_id,
                [(r.number, r.coordinate, r.player_id, r.timestamp) for r in items],
            )

    def suspend(self):
        if self.finished:
            return
        self.flush_cache()
        if self.game_id is not None:
            self.db.log_operation(self.game_id, "suspend", f"moves={len(self.history)}")
        print("对局已保存为未完成状态，可通过 Continue Battle 继续。")

    def _conclude(self, outcome):
        self.end_time = time.time()
        self.flush_cache()
        if outcome == DRAW:
            self.is_draw = True
            self.winner_index = None
            winner_id = None
        else:
            self.winner_index = outcome
            winner_id = self.players[outcome].player_id
        moves = ";".join(r.coordinate for r in self.history)
        self.db.finish_game(self.game_id, winner_id, self.end_time, len(self.history), moves)
        self.db.log_operation(self.game_id, "finish", self.describe_result(), self.end_time)
        self.finished = True
        self.can_undo = False

    def describe_result(self):
        if not self.finished:
            return "in progress"
        if self.is_draw:
            return "Draw"
        suffix = " (by forfeit)" if self.forfeited else ""
        return f"{self.players[self.winner_index].name} wins{suffix}"

    # ------------------------------------------------------------ actions
    def make_move(self, text):
        if self.finished:
            return False
        try:
            coord, undo = self._apply_coordinate(text)
        except ValueError as exc:
            print(f"  ! {exc}")
            return False
        rec = self._append_record(coord, undo)
        for msg in self._post_move_messages(rec):
            print(msg)
        outcome = self._check_outcome(rec)
        if outcome is not None:
            self._conclude(outcome)
        return True

    def undo_last_move(self):
        if not self.can_undo or not self.history:
            print("只能撤销最后一步，且每步只能撤销一次。")
            return False
        rec = self.history.pop()
        if self.cache.remove(rec.number) is None and self.game_id is not None:
            self.db.mark_move_undone(self.game_id, rec.number)
        self._revert(rec.undo_data)
        self.current_index = rec.side_index
        self.can_undo = False
        if self.game_id is not None:
            self.db.log_operation(self.game_id, "undo", f"move {rec.number} {rec.coordinate}")
        print(f"已撤销第 {rec.number} 步 ({rec.coordinate})。")
        return True

    def forfeit(self):
        loser = self.current_index
        self.forfeited = True
        self._conclude(1 - loser)

    def show_tip(self):
        print("当前对局不提供提示功能。")

    # ------------------------------------------------------------ rendering
    def render(self):
        style = self.config.get_display_style()
        print()
        print(self.board.render(style))
        last = self.history[-1].coordinate if self.history else "-"
        print(f"Moves: {len(self.history)}   Last move: {last}")
        if not self.finished:
            side = self.SIDE_LABELS[self.current_index]
            print(f"Turn: {self.players[self.current_index].name} [{side}]")

    def print_help(self):
        print(f"Move input: {self.MOVE_HINT}")
        print("Commands: undo (u) | forfeit | tip | save/exit (q) | help (h)")

    # ------------------------------------------------------------ loop
    def run(self):
        if self.game_id is None:
            self.start_session()
        self.print_help()
        self.render()
        while not self.finished:
            try:
                text = input(f"{self.players[self.current_index].name}> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return
            if not text:
                continue
            cmd = text.lower()
            if cmd in ("help", "h", "?"):
                self.print_help()
            elif cmd in ("undo", "u"):
                if self.undo_last_move():
                    self.render()
            elif cmd in ("forfeit", "resign"):
                if confirm("Confirm forfeit? (y/n): "):
                    self.forfeit()
            elif cmd in ("exit", "quit", "q", "save"):
                self.suspend()
                return
            elif cmd == "tip":
                self.show_tip()
            else:
                if self.make_move(text):
                    self.render()
        print(f"Battle finished: {self.describe_result()}")

    # ------------------------------------------------------------ hooks
    def _apply_coordinate(self, text):
        """Validate and apply a move for the current side. Returns (canonical, undo_data)."""
        raise NotImplementedError

    def _revert(self, undo_data):
        raise NotImplementedError

    def _check_outcome(self, rec):
        """Return None to continue, DRAW, or the winner's player index."""
        raise NotImplementedError

    def _post_move_messages(self, rec):
        return []
