"""Common battle flow shared by all board games.

Sides: 1 = player1 (first mover), 2 = player2.
Moves are stored as tokens; the token format is defined by each game.
"""

import os
import time

DEFAULT_CACHE_INTERVAL = 5


class BaseGame:
    GAME_TYPE = None
    GAME_NAME = ""
    SIDE_NAMES = {1: "先手", 2: "后手"}

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.move_tokens = []
        self.side_to_move = 1
        self.finished = False
        self.winner_side = None
        self.operation_log = []
        self._undo_info = None
        self._unsaved_moves = 0

    # ----- helpers -----
    @staticmethod
    def serialize_moves(tokens):
        return ";".join(tokens)

    @staticmethod
    def deserialize_moves(text):
        return [item for item in (text or "").split(";") if item.strip()]

    @property
    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.board_style

    @property
    def cache_interval(self):
        if self.config_manager is None:
            return DEFAULT_CACHE_INTERVAL
        return max(1, int(self.config_manager.cache_interval))

    def player_of(self, side):
        return self.player1 if side == 1 else self.player2

    @staticmethod
    def opponent_of(side):
        return 3 - side

    def side_name(self, side):
        return f"{self.player_of(side).name}({self.SIDE_NAMES[side]})"

    def _log(self, message):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        entry = f"[{stamp}] [{self.GAME_TYPE}] game={self.game_id} {message}"
        self.operation_log.append(entry)
        log_path = self.config_manager.log_path if self.config_manager is not None else None
        if log_path:
            try:
                os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
                with open(log_path, "a", encoding="utf-8") as handle:
                    handle.write(entry + "\n")
            except OSError:
                pass

    # ----- persistence -----
    def start_record(self, start_time=None):
        if self.game_id is None:
            ts = time.time() if start_time is None else start_time
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                ts,
            )
            self._log("battle started")
        return self.game_id

    def _flush(self, force=False):
        """Cache-based logging: persist progress every `cache_interval` moves or when forced."""
        if self.game_id is None:
            return
        if not force and self._unsaved_moves < self.cache_interval:
            return
        self.db_manager.update_progress(
            self.game_id,
            len(self.move_tokens),
            self.serialize_moves(self.move_tokens),
            time.time(),
        )
        self._unsaved_moves = 0

    def finish_game(self, outcome):
        """outcome: 1/2 for the winning side, 0 for a draw."""
        if self.finished:
            return
        self.start_record()
        self.finished = True
        if outcome in (1, 2):
            self.winner_side = outcome
            winner_id = self.player_of(outcome).player_id
        else:
            self.winner_side = 0
            winner_id = None
        self.db_manager.finish_game(
            self.game_id,
            winner_id,
            time.time(),
            len(self.move_tokens),
            self.serialize_moves(self.move_tokens),
        )
        self._unsaved_moves = 0
        self._log(f"finished winner={winner_id}")

    def suspend(self):
        """Save unfinished battle state so it can be continued later."""
        if self.finished:
            return
        self.start_record()
        self._flush(force=True)
        self._log("suspended")

    # ----- actions -----
    def try_move(self, text):
        if self.finished:
            return False, "对局已经结束。"
        try:
            token = self._text_to_token(text)
            info = self._apply_token(token)
        except ValueError as exc:
            return False, str(exc)
        mover = self.side_to_move
        self.move_tokens.append(token)
        self._undo_info = info
        self.side_to_move = self.opponent_of(mover)
        self.start_record()
        self._unsaved_moves += 1
        self._flush()
        self._log(f"move {token} by side {mover}")
        outcome = self._check_outcome(info, mover)
        if outcome is not None:
            self.finish_game(outcome)
        return True, f"{self.side_name(mover)} 落子成功。"

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if self._undo_info is None or not self.move_tokens:
            return False, "只能撤销上一步棋（且只能撤销一次）。"
        info = self._undo_info
        self._revert(info)
        self.move_tokens.pop()
        self.side_to_move = self.opponent_of(self.side_to_move)
        self._undo_info = None
        self._flush(force=True)
        self._log("undo last move")
        return True, "已悔棋。"

    def forfeit(self):
        if self.finished:
            return False, "对局已经结束。"
        loser = self.side_to_move
        self._log(f"forfeit by side {loser}")
        self.finish_game(self.opponent_of(loser))
        return True, f"{self.side_name(loser)} 认输。"

    def restore(self, game_id, tokens):
        """Rebuild an unfinished battle from stored move tokens (data recovery)."""
        self.game_id = game_id
        self.move_tokens = []
        self._undo_info = None
        self.side_to_move = 1
        for token in tokens:
            info = self._apply_token(token)
            mover = self.side_to_move
            self.move_tokens.append(token)
            self._undo_info = info
            self.side_to_move = self.opponent_of(mover)
            outcome = self._check_outcome(info, mover)
            if outcome is not None:
                self.finish_game(outcome)
                break
        self._unsaved_moves = 0
        self._log(f"restored {len(self.move_tokens)} moves")

    def result_message(self):
        if self.winner_side in (1, 2):
            return f"对局结束，胜者：{self.side_name(self.winner_side)}"
        if self.winner_side == 0:
            return "对局结束：和棋。"
        return "对局未结束。"

    def hint_message(self):
        return False, "该棋类暂不支持提示功能。"

    def run(self, input_func=input, output_func=print):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        self.start_record()
        while not self.finished:
            self.render(output_func)
            prompt = (f"{self.side_name(self.side_to_move)} 请输入 "
                      f"[坐标 / u悔棋 / f认输 / h提示 / q暂存退出]: ")
            try:
                text = input_func(prompt)
            except (EOFError, KeyboardInterrupt):
                output_func("")
                self.suspend()
                return "suspended"
            command = (text or "").strip()
            lowered = command.lower()
            if lowered in ("q", "quit", "exit"):
                self.suspend()
                output_func("对局已暂存，可通过“继续对局”恢复。")
                return "suspended"
            if lowered in ("u", "undo"):
                _, message = self.undo()
            elif lowered in ("f", "forfeit"):
                _, message = self.forfeit()
            elif lowered in ("h", "hint"):
                _, message = self.hint_message()
            elif not command:
                _, message = False, "输入不能为空，请重新输入。"
            else:
                _, message = self.try_move(command)
            output_func(message)
        self.render(output_func)
        output_func(self.result_message())
        return "finished"

    # ----- hooks for subclasses -----
    def render(self, output_func=print):
        raise NotImplementedError

    def _text_to_token(self, text):
        raise NotImplementedError

    def _apply_token(self, token):
        """Validate and apply a token for side_to_move. Returns undo info. Raises ValueError."""
        raise NotImplementedError

    def _revert(self, info):
        raise NotImplementedError

    def _check_outcome(self, info, mover):
        """Return None if game continues, 0 for draw, or the winning side."""
        raise NotImplementedError
