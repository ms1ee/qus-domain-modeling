"""Shared battle logic: persistence, recovery cache, undo, forfeit, and console loop."""
import time

SEQUENCE_SEPARATOR = " "


class BattleBase:
    """Common state and behaviour for Gomoku and Xiangqi battles."""

    GAME_TYPE = None
    FIRST_SIDE = None
    SECOND_SIDE = None
    CACHE_SIZE = 5
    HELP_TEXT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.history = []
        self.finished = False
        self.winner = None
        self.current_side = self.FIRST_SIDE
        self.side_players = {self.FIRST_SIDE: player1, self.SECOND_SIDE: player2}
        self.pending_moves = 0
        self.undo_allowed = False
        self._replaying = False

    # ----- helpers -------------------------------------------------------
    def opposite_side(self, side):
        return self.SECOND_SIDE if side == self.FIRST_SIDE else self.FIRST_SIDE

    def current_player(self):
        return self.side_players[self.current_side]

    def side_name(self, side):
        return str(side)

    def board_style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def move_sequence(self):
        return SEQUENCE_SEPARATOR.join(entry["token"] for entry in self.history)

    # ----- persistence ---------------------------------------------------
    def start_record(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        return self.game_id

    def _log(self, action, details=""):
        if self.game_id is not None:
            self.db.log_operation(self.game_id, action, details)

    def _flush(self, force=False):
        """Write the move sequence to the database every CACHE_SIZE moves (recovery cache)."""
        if self.game_id is None or self._replaying:
            return
        if force or self.pending_moves >= self.CACHE_SIZE:
            self.db.update_game_progress(self.game_id, self.move_sequence(), len(self.history))
            self.pending_moves = 0

    def flush_cache(self):
        self._flush(force=True)

    def _after_move(self):
        self.undo_allowed = True
        self.pending_moves += 1
        self._flush()

    def _finish(self, winner_player):
        self.finished = True
        self.winner = winner_player
        self.end_time = time.time()
        if self.game_id is not None:
            winner_id = winner_player.player_id if winner_player is not None else None
            self.db.finish_game(
                self.game_id, winner_id, self.end_time, len(self.history), self.move_sequence()
            )
            self.pending_moves = 0

    # ----- recovery ------------------------------------------------------
    def replay(self, tokens):
        """Rebuild the position from stored move tokens (used when continuing a battle)."""
        self._replaying = True
        try:
            for token in tokens:
                ok, _ = self.make_move(token)
                if not ok:
                    raise ValueError(f"invalid stored move: {token}")
        finally:
            self._replaying = False
        self.pending_moves = 0

    def suspend(self):
        if self.game_id is not None and not self.finished:
            self._log("suspend", f"moves={len(self.history)}")
            self._flush(force=True)

    # ----- actions -------------------------------------------------------
    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if not self.history or not self.undo_allowed:
            return False, "只能撤销上一步棋"
        entry = self.history.pop()
        self._revert(entry)
        self.current_side = entry["side"]
        self.undo_allowed = False
        self._log("undo", entry["token"])
        self._flush(force=True)
        return True, f"已撤销上一步 {entry['token']}"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束"
        loser = self.current_player()
        winner = self.side_players[self.opposite_side(self.current_side)]
        self._log("forfeit", f"{loser.name} forfeited")
        self._finish(winner)
        return True, f"{loser.name} 认输，{winner.name} 获胜"

    def tip(self):
        return False, "该游戏暂不提供提示功能"

    # ----- console loop --------------------------------------------------
    def run(self, input_func=input, output=print):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        self.start_record()
        output(self.HELP_TEXT)
        output(self.render_board(self.board_style()))
        while not self.finished:
            prompt = f"[{self.side_name(self.current_side)} {self.current_player().name}] 请输入走法或指令: "
            try:
                raw = input_func(prompt)
            except (EOFError, KeyboardInterrupt):
                output("\n对局已自动保存，可稍后通过 Continue Battle 继续。")
                self.suspend()
                return "suspended"
            text = (raw or "").strip()
            command = text.lower()
            if command in ("q", "quit", "exit", "back"):
                self.suspend()
                output("对局已保存并返回主菜单。")
                return "suspended"
            if command in ("h", "help"):
                output(self.HELP_TEXT)
                continue
            if command in ("u", "undo"):
                ok, msg = self.undo()
            elif command in ("f", "forfeit", "resign"):
                ok, msg = self.forfeit()
            elif command in ("t", "tip"):
                ok, msg = self.tip()
            else:
                ok, msg = self.make_move(text)
            output(msg)
            if ok:
                output(self.render_board(self.board_style()))
        if self.winner is not None:
            output(f"对局结束！获胜者：{self.winner.name}")
        return "finished"

    # ----- hooks for subclasses -----------------------------------------
    def make_move(self, text):
        raise NotImplementedError

    def render_board(self, style="standard"):
        raise NotImplementedError

    def _revert(self, entry):
        raise NotImplementedError
