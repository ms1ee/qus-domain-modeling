"""Common battle flow shared by all board games: moves, undo, forfeit, suspend and persistence."""

import time

CACHE_INTERVAL = 5


class BaseGame:
    GAME_TYPE = ""
    FIRST_SIDE = ""
    SECOND_SIDE = ""
    SIDE_LABELS = {}
    EXAMPLE_MOVE = ""
    TIP_MIN_MOVES = 10
    CELL_WIDTHS = {"compact": 1, "standard": 2, "expanded": 3}

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.history = []
        self.status = "ongoing"
        self.finished = False
        self.winner = None
        self.forfeit_by = None
        self.undo_allowed = False

    # ----- common queries -----
    def side_to_move(self):
        return self.FIRST_SIDE if len(self.history) % 2 == 0 else self.SECOND_SIDE

    def player_for_side(self, side):
        return self.player1 if side == self.FIRST_SIDE else self.player2

    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def move_sequence(self):
        return ";".join(move["token"] for move in self.history)

    def get_tip(self):
        return None

    # ----- hooks implemented by subclasses -----
    def _try_move(self, text):
        raise NotImplementedError

    def _revert_last(self, move):
        raise NotImplementedError

    def _check_end(self):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    # ----- lifecycle -----
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self.db.log_operation(self.game_id, "start",
                              f"{self.player1.name} vs {self.player2.name}", self.start_time)

    def resume(self, game_id, start_time, moves):
        """Restore an unfinished battle by replaying its stored (non-undone) moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.history = []
        for move in moves:
            ok, message = self._try_move(move["coordinate"])
            if not ok:
                raise ValueError(f"第{move['sequence_number']}步无法恢复: {message}")
        self.status = "ongoing"
        self.finished = False
        self.undo_allowed = bool(self.history)
        self.db.set_status(game_id, "ongoing")
        self.db.log_operation(game_id, "resume", f"恢复至第{len(self.history)}步")

    def run(self):
        """Interactive loop. Returns the final status: finished / forfeited / suspended."""
        try:
            while not self.finished:
                self.render()
                side = self.side_to_move()
                player = self.player_for_side(side)
                prompt = (f"[{player.name} 执{self.SIDE_LABELS.get(side, side)}] "
                          f"输入走法(如 {self.EXAMPLE_MOVE}) | u=悔棋 f=认输 t=提示 q=暂停: ")
                text = input(prompt).strip()
                command = text.lower()
                if command in ("q", "quit"):
                    self.suspend()
                    return "suspended"
                if command in ("f", "forfeit"):
                    self.forfeit(player)
                    break
                if command in ("u", "undo"):
                    if not self.undo():
                        print("当前无法悔棋：只能撤销最后一步，且每步只能撤销一次。")
                    continue
                if command in ("t", "tip"):
                    self._show_tip()
                    continue
                if not text:
                    continue
                self._play_input(text)
        except (EOFError, KeyboardInterrupt):
            print()
            self.suspend()
            return "suspended"
        self.render()
        self._finalize()
        return self.status

    def _play_input(self, text):
        ok, message = self._try_move(text)
        if not ok:
            print(message)
            return False
        move = self.history[-1]
        seq = len(self.history)
        self.undo_allowed = True
        now = time.time()
        self.db.record_move(self.game_id, seq, move["side"], move["token"], now)
        self.db.log_operation(self.game_id, "move", f"第{seq}步 {move['token']}", now)
        self._check_end()
        self._sync_progress()
        if seq % CACHE_INTERVAL == 0:
            self.db.save_cache(self.game_id, seq, self.move_sequence(), now)
        return True

    def _show_tip(self):
        if len(self.history) < self.TIP_MIN_MOVES:
            print(f"提示仅在对局进行到第{self.TIP_MIN_MOVES}步及以后提供。")
            return
        tip = self.get_tip()
        print(tip if tip else "本游戏暂不提供提示。")

    def undo(self):
        """Undo only the last move, once per move."""
        if not self.history or not self.undo_allowed or self.finished:
            return False
        move = self.history.pop()
        self._revert_last(move)
        self.undo_allowed = False
        seq = len(self.history) + 1
        if self.game_id is not None:
            self.db.mark_move_undone(self.game_id, seq)
            self.db.log_operation(self.game_id, "undo", f"撤销第{seq}步 {move['token']}")
            self._sync_progress()
        print(f"已撤销第{seq}步 {move['token']}。")
        return True

    def forfeit(self, player):
        self.winner = self.opponent_of(player)
        self.forfeit_by = player.player_id
        self.status = "forfeited"
        self.finished = True
        if self.game_id is not None:
            self.db.log_operation(self.game_id, "forfeit", f"{player.name} 认输")
        print(f"{player.name} 认输，{self.winner.name} 获胜。")

    def suspend(self):
        self.status = "suspended"
        if self.game_id is not None:
            self._sync_progress()
            self.db.log_operation(self.game_id, "suspend", f"暂停于第{len(self.history)}步")
            self.db.set_system_state(time.time(), self.game_id)
        print("对局已暂停，可通过【继续对战】恢复。")

    def _sync_progress(self):
        self.db.update_game_progress(self.game_id, len(self.history), self.move_sequence(), self.status)

    def _declare_result(self, winner, status="finished"):
        self.winner = winner
        self.status = status
        self.finished = True

    def _finalize(self):
        now = time.time()
        winner_id = self.winner.player_id if self.winner else None
        self.db.finish_game(
            self.game_id, winner_id, now, len(self.history), self.move_sequence(),
            status=self.status, forfeit_by=self.forfeit_by,
            display_style=self.config.get_display_style())
        self.db.log_operation(self.game_id, "finish", f"status={self.status}, winner={winner_id}", now)
        self.db.set_system_state(now, None)
