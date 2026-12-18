"""Shared battle lifecycle: start, resume, move history, undo, forfeit and persistence."""

import time


class BattleBase:
    GAME_TYPE = None
    CACHE_INTERVAL = 5
    HELP_TEXT = (
        "命令：<走法> 落子 | u 悔棋(仅最后一步) | f 认输 | h 帮助 | q 保存并返回菜单"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.history = []  # list of (token, undo_info)
        self.finished = False
        self.winner = None
        self.quit_requested = False
        self.can_undo = False

    # ------------------------------------------------------------ state
    @property
    def move_tokens(self):
        return [token for token, _ in self.history]

    def current_player(self):
        return self.player1 if len(self.history) % 2 == 0 else self.player2

    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    @staticmethod
    def _now():
        return int(time.time())

    def _log(self, entry):
        if self.game_id is not None:
            self.db.add_log(self.game_id, entry, self._now())

    def _save_cache(self):
        if self.game_id is not None:
            self.db.update_move_sequence(
                self.game_id, len(self.history), " ".join(self.move_tokens)
            )

    # --------------------------------------------------------- lifecycle
    def start_new(self):
        self.start_time = self._now()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("对局开始")

    def resume(self, game_id, start_time, tokens):
        self.game_id = game_id
        self.start_time = start_time
        for token in tokens:
            if not self._replay_token(token):
                raise ValueError(f"非法走法记录: {token}")
        self.can_undo = False
        self._log("对局恢复")

    def _record(self, token, undo_info):
        self.history.append((token, undo_info))
        self.can_undo = True
        self._log(f"第{len(self.history)}手 {token}")
        if len(self.history) % self.CACHE_INTERVAL == 0:
            self._save_cache()

    def undo(self, output_func):
        if not self.history:
            output_func("当前没有可以悔的棋。")
            return False
        if not self.can_undo:
            output_func("只能悔最后一步棋。")
            return False
        token, undo_info = self.history.pop()
        self._revert_token(token, undo_info)
        self.can_undo = False
        self._log(f"悔棋 {token}")
        self._save_cache()
        output_func("已悔棋。")
        return True

    def forfeit(self, output_func):
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._finish(winner)
        output_func(f"{loser.name} 认输，{winner.name} 获胜。")

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self._log("对局结束")
        self.db.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            self._now(),
            len(self.history),
            " ".join(self.move_tokens),
        )

    # --------------------------------------------------------- main loop
    def run(self, input_func=input, output_func=print):
        if self.game_id is None:
            self.start_new()
        output_func("输入 h 查看帮助。")
        while not self.finished:
            output_func(self.render())
            player = self.current_player()
            output_func(f"轮到 {player.name} 行动。")
            try:
                text = input_func("> ")
            except EOFError:
                text = "q"
            text = (text or "").strip()
            if not text:
                continue
            lower = text.lower()
            if lower in ("q", "quit", "save"):
                self.quit_requested = True
                self._save_cache()
                output_func("对局已保存，可通过【继续对局】恢复。")
                break
            if lower in ("h", "help"):
                output_func(self.HELP_TEXT)
                continue
            if lower in ("u", "undo"):
                self.undo(output_func)
                continue
            if lower in ("f", "forfeit"):
                self.forfeit(output_func)
                continue
            self.handle_input(text, output_func)

        if self.finished:
            output_func(self.render())
            if self.winner is not None:
                output_func(f"对局结束！胜者：{self.winner.name}")
            else:
                output_func("对局结束：和棋。")
        return self.finished

    # ------------------------------------------- subclass responsibilities
    def render(self):
        raise NotImplementedError

    def handle_input(self, text, output_func):
        raise NotImplementedError

    def _replay_token(self, token):
        raise NotImplementedError

    def _revert_token(self, token, undo_info):
        raise NotImplementedError
