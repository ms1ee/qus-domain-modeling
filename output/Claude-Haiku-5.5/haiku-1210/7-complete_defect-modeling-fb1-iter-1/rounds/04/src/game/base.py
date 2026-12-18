"""Shared battle state handling for all board games."""
import time

from data.cache import MoveCache


class BaseGame:
    """Common battle logic: turns, history, undo (last move only), forfeit, persistence."""

    GAME_TYPE = None

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.current_index = 0
        self.history = []
        self.last_record = None
        self.game_id = None
        self.cache = None
        self.start_time = None
        self.end_time = None
        self.winner = None
        self.finished = False
        self.victory_result = None

    # ----- helpers -----
    @property
    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def current_player(self):
        return self.players[self.current_index]

    def move_sequence(self):
        return " ".join(record["token"] for record in self.history)

    def side_label(self, index):
        return "玩家%d" % (index + 1)

    def turn_text(self):
        return "当前回合: %s [%s]" % (self.current_player().name, self.side_label(self.current_index))

    def _switch_turn(self):
        self.current_index = 1 - self.current_index

    def _push(self, token, undo_info):
        record = {"token": token, "mover": self.current_index, "undo": dict(undo_info)}
        self.history.append(record)
        self.last_record = record

    def _log(self, operation_type, details):
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_log(operation_type, details, self.game_id)

    def _flush(self):
        if self.db_manager is None or self.game_id is None:
            return
        if self.cache is not None:
            self.cache.flush(len(self.history), self.move_sequence())
        else:
            self.db_manager.save_progress(self.game_id, len(self.history), self.move_sequence())

    def is_draw(self):
        return False

    # ----- subclass hooks -----
    def _apply(self, text):
        """Validate and apply a move. Returns (ok, message, token)."""
        raise NotImplementedError

    def _revert(self, undo_info):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    # ----- lifecycle -----
    def start(self):
        """Create the battle record in the database and start the cache."""
        self.start_time = time.time()
        if self.db_manager is not None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
                self.start_time, self.board_style)
            self.cache = MoveCache(self.db_manager, self.game_id)
            self._log("start", "%s: %s vs %s" % (self.GAME_TYPE, self.player1.name, self.player2.name))
        return self.game_id

    def resume(self, game_id, tokens):
        """Restore an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = time.time()
        if self.db_manager is not None:
            self.cache = MoveCache(self.db_manager, game_id)
        for token in tokens:
            ok, message, _ = self._apply(token)
            if not ok:
                raise ValueError("非法走法 %s: %s" % (token, message))
        if self.winner is not None:
            self.finished = True
            self.victory_result = "win"
        self._log("resume", "recovered %d moves" % len(self.history))
        return True

    def make_move(self, text):
        """Play a move typed by the user. Returns (ok, message)."""
        if self.finished:
            return False, "对局已结束"
        ok, message, _ = self._apply(text)
        if not ok:
            return False, message
        if self.cache is not None:
            self.cache.record_move(len(self.history), self.move_sequence())
        if self.winner is not None:
            self.finish_battle("win")
        elif self.is_draw():
            self.finish_battle("draw")
        return True, message

    def undo(self):
        """Undo only the most recent move. Returns (ok, message)."""
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if self.last_record is None:
            return False, "只能撤销最近一步走法，当前没有可撤销的走法"
        record = self.last_record
        self.history.pop()
        self._revert(record["undo"])
        self.current_index = record["mover"]
        self.winner = None
        self.last_record = None
        self._log("undo", "undo move %s" % record["token"])
        self._flush()
        return True, "已撤销走法 %s" % record["token"]

    def forfeit(self, index=None):
        """Player `index` (default: player to move) gives up. Returns (ok, message)."""
        if self.finished:
            return False, "对局已结束"
        if index is None:
            index = self.current_index
        loser = self.players[index]
        self.winner = self.players[1 - index]
        self._log("forfeit", "%s forfeits" % loser.name)
        self.finish_battle("forfeit")
        return True, "%s 认输，%s 获胜" % (loser.name, self.winner.name)

    def finish_battle(self, victory_result):
        if self.finished:
            return
        self.finished = True
        self.victory_result = victory_result
        self.end_time = time.time()
        if self.db_manager is not None and self.game_id is not None:
            winner_id = self.winner.player_id if self.winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, self.end_time,
                                        len(self.history), self.move_sequence(), victory_result)
            self._log("finish", "result=%s winner=%s" % (victory_result, winner_id))

    def persist(self):
        """Save unfinished battle progress so it can be continued later."""
        if self.finished or self.game_id is None or self.db_manager is None:
            return False
        self._flush()
        self._log("suspend", "battle saved on exit")
        return True
