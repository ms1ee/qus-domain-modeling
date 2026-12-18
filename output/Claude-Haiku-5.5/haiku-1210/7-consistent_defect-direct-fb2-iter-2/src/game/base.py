"""Shared battle flow: record handling, periodic caching, finishing and the input loop."""

import time

SAVE_INTERVAL = 5


class BaseBattle:
    """Common behaviour of a two-player board game battle."""

    GAME_TYPE = ""
    SIDE_NAMES = ("先手", "后手")
    SAVE_INTERVAL = SAVE_INTERVAL

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.tokens = []          # move tokens in order
        self.saved_count = 0      # number of tokens already cached in the database
        self.finished = False
        self.exit_requested = False
        self.winner = None
        self.result_reason = ""
        self.message = ""

    # ------------------------------------------------------------------
    # Turn helpers
    # ------------------------------------------------------------------
    def side_to_move(self):
        """0 = player1 side, 1 = player2 side."""
        return len(self.tokens) % 2

    def player_for_side(self, side):
        return self.player1 if side == 0 else self.player2

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def attach_record(self, game_id, start_time):
        self.game_id = game_id
        self.start_time = start_time

    def restore_from_record(self, game_id, start_time, tokens):
        """Rebuild an unfinished battle from its stored move sequence."""
        self.attach_record(game_id, start_time)
        for token in tokens:
            if not self._apply_token(token):
                raise ValueError(f"非法走法记录: {token}")
            self.tokens.append(token)
        self.saved_count = len(self.tokens)
        self.message = f"已从异常中断处恢复 {len(self.tokens)} 步对局数据。"

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                self.start_time,
            )

    def _save_progress(self):
        if self.game_id is None:
            return
        self.db.save_progress(self.game_id, self.tokens)
        self.saved_count = len(self.tokens)

    def _after_token_added(self):
        if len(self.tokens) - self.saved_count >= self.SAVE_INTERVAL:
            self._save_progress()

    def _commit_token(self, token):
        self.tokens.append(token)
        self._after_token_added()

    def _finish(self, winner_side, reason=""):
        self.end_time = int(time.time())
        self.winner = None if winner_side is None else self.player_for_side(winner_side)
        self._ensure_record()
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db.finish_game(
            self.game_id,
            winner_id,
            self.end_time,
            len(self.tokens),
            self.tokens,
        )
        self.saved_count = len(self.tokens)
        self.result_reason = reason
        self.finished = True
        if self.winner is not None:
            self.message = f"对局结束：{self.winner.name} 获胜（{reason}）。"
        else:
            self.message = f"对局结束：平局（{reason}）。"

    # ------------------------------------------------------------------
    # Display and loop
    # ------------------------------------------------------------------
    def render(self):
        raise NotImplementedError

    def show(self):
        print()
        print(self.render())
        side = self.side_to_move()
        if not self.finished:
            print(f"当前回合: {self.player_for_side(side).name}（{self.SIDE_NAMES[side]}） | 已走 {len(self.tokens)} 步")
        if self.message:
            print(self.message)
            self.message = ""

    def handle_input(self, text):
        raise NotImplementedError

    def _apply_token(self, token):
        raise NotImplementedError

    def run(self):
        self._ensure_record()
        while not self.finished and not self.exit_requested:
            self.show()
            side = self.side_to_move()
            prompt = f"[{self.player_for_side(side).name}] > "
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                self.exit_requested = True
                break
            self.handle_input(line)
        if self.finished:
            self.show()
            return "finished"
        self._save_progress()
        print("对局已暂存，可在主菜单选择【继续对局】恢复。")
        return "saved"
