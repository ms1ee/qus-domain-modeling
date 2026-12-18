"""Shared battle lifecycle logic for all board games."""
import time

from data.battle_cache import BattleCache

REASON_LABELS = {
    "five_in_row": "五连获胜",
    "forfeit": "认输",
    "checkmate": "将死",
    "stalemate": "困毙",
    "draw": "和棋",
    "move_limit": "长时间无吃子判和",
}


class BaseBattle:
    """Common state, persistence and command handling for a two-player battle."""

    GAME_TYPE = None

    def __init__(self, player1, player2, db_manager, config_manager, first_color, second_color):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config_manager = config_manager
        self.first_color = first_color
        self.second_color = second_color
        self.current_color = first_color
        self.tokens = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.cache = None
        self.is_finished = False
        self.winner_color = None
        self.result_reason = None
        self.can_undo = False
        self._replaying = False

    # ----- properties and helpers ----------------------------------------
    @property
    def display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def opponent_color(self, color):
        return self.second_color if color == self.first_color else self.first_color

    def player_of(self, color):
        return self.player1 if color == self.first_color else self.player2

    def color_of_player(self, player_id):
        if self.player1.player_id == player_id:
            return self.first_color
        if self.player2.player_id == player_id:
            return self.second_color
        return None

    def total_moves(self):
        return len(self.tokens)

    def serialize(self):
        return " ".join(self.tokens)

    def color_name(self, color):
        return str(color)

    def color_symbol(self, color):
        return str(color)

    def turn_description(self):
        if self.is_finished:
            return self.result_text()
        player = self.player_of(self.current_color)
        return f"轮到 {player.name}（{self.color_symbol(self.current_color)}）行动"

    # ----- lifecycle -----------------------------------------------------
    def _attach(self, game_id, start_time):
        self.game_id = game_id
        self.start_time = start_time
        self.cache = BattleCache(self.db, game_id)

    def start_new(self, start_time=None):
        """Create the battle record in the database and begin the game."""
        start_time = start_time if start_time is not None else time.time()
        game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, start_time
        )
        self._attach(game_id, start_time)
        self.cache.mark_flushed(0, "")
        return game_id

    def resume(self, game_id, start_time, move_sequence):
        """Rebuild an unfinished battle by replaying its stored moves."""
        self._attach(game_id, start_time)
        self._replaying = True
        try:
            for token in (move_sequence or "").split():
                ok, message = self.make_move(token)
                if not ok:
                    raise ValueError(f"无法恢复走法 {token}: {message}")
        finally:
            self._replaying = False
        self.can_undo = False
        self.cache.mark_flushed(len(self.tokens), self.serialize())
        return self.game_id

    def _sync(self, force=False):
        if self.cache is None or self._replaying:
            return
        self.cache.update(len(self.tokens), self.serialize(), force=force)

    def _finish(self, winner_color, reason, description=""):
        self.is_finished = True
        self.winner_color = winner_color
        self.result_reason = reason
        self.can_undo = False
        end_time = time.time()
        self.end_time = end_time
        self.db.log_operation(self.game_id, reason, description or reason, end_time)
        self._sync(force=True)
        winner_id = self.player_of(winner_color).player_id if winner_color else None
        self.db.finish_game(
            self.game_id, winner_id, end_time, len(self.tokens), self.serialize()
        )

    def pause(self):
        """Save the current state so the battle can be continued later."""
        if self.is_finished or self.game_id is None:
            return
        self._sync(force=True)
        self.db.log_operation(self.game_id, "pause", "对局暂停并保存", time.time())

    def forfeit(self, color):
        if self.is_finished:
            return False, "对局已结束"
        winner = self.opponent_color(color)
        loser_name = self.player_of(color).name
        winner_name = self.player_of(winner).name
        self._finish(winner, "forfeit", f"{loser_name} 认输")
        return True, f"{loser_name} 认输，{winner_name} 获胜"

    def undo(self):
        """Undo only the most recent move."""
        if self.is_finished:
            return False, "对局已结束，无法悔棋"
        if not self.can_undo or not self.tokens:
            return False, "只能撤销最近一步棋"
        token = self.tokens[-1]
        self._revert_last()
        self.tokens.pop()
        self.can_undo = False
        self.db.log_operation(self.game_id, "undo", f"撤销走法 {token}", time.time())
        self._sync(force=True)
        return True, f"已撤销走法 {token}"

    def result_text(self):
        if not self.is_finished:
            return "对局尚未结束"
        label = REASON_LABELS.get(self.result_reason, self.result_reason)
        if self.winner_color is None:
            return f"对局结束：和棋（{label}）"
        winner = self.player_of(self.winner_color)
        return f"对局结束：{winner.name}（{self.color_symbol(self.winner_color)}）获胜（{label}）"

    # ----- hooks for subclasses -----------------------------------------
    def make_move(self, text):
        raise NotImplementedError

    def _revert_last(self):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def tip(self):
        raise NotImplementedError
