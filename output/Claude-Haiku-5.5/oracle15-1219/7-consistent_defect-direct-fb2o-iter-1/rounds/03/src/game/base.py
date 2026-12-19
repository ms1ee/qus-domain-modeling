"""Shared battle flow for all board games: command loop, undo, forfeit and persistence."""

import time

SAVE_INTERVAL = 5

HELP_TEXT = (
    "命令: <坐标>走子/落子 | undo 悔棋(仅可撤销上一步) | giveup 认输 | "
    "tip 提示 | save 保存并返回 | help 帮助"
)


class MoveError(ValueError):
    """A rejected move; the message is shown to the player in Chinese."""


class BaseGame:
    """Common state and command handling. Subclasses implement the rules."""

    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.input_func = input
        self.output_func = print
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.last_move = None  # (mover, record) for the single undo allowed
        self.operation_log = []
        self.current_player = player1
        self.finished = False
        self.suspended = False
        self.winner = None

    # ------------------------------------------------------------ helpers
    def _say(self, text):
        self.output_func(text)

    def _log(self, operation):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append(f"[{stamp}] {operation}")
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.log_operation(self.game_id, operation)

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def switch_player(self):
        self.current_player = self.opponent_of(self.current_player)

    def board_style(self):
        style = "standard"
        if self.config_manager is not None:
            style = self.config_manager.get("board_style", "standard")
        return style if style in ("compact", "standard", "expanded") else "standard"

    def save_progress(self):
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.save_progress(self.game_id, " ".join(self.moves), len(self.moves))

    # ------------------------------------------------------------ hooks for subclasses
    def render(self):
        raise NotImplementedError

    def _apply_move(self, text):
        """Validate and apply a move for the current player.

        Returns (canonical_token, record). Raises MoveError on rejection.
        """
        raise NotImplementedError

    def _revert_move(self, record):
        raise NotImplementedError

    def _is_winning_move(self, record):
        """Called right after a move was applied; True if the mover wins."""
        raise NotImplementedError

    def show_tip(self):
        self._say("该游戏暂不支持提示功能。")

    # ------------------------------------------------------------ lifecycle
    def start_new(self):
        """Create a database record for a new battle and run it."""
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self._log(f"battle started: {self.player1.name} vs {self.player2.name}")
        return self.run()

    def resume(self, game_id, move_text=""):
        """Restore a saved battle by replaying its move sequence, then run it."""
        record = self.db_manager.get_game(game_id)
        if record is None:
            raise ValueError("对局不存在")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self._replay(move_text.split())
        if not self.suspended:
            self._log("battle resumed")
            return self.run()
        return None

    def _replay(self, tokens):
        for token in tokens:
            try:
                canonical, record = self._apply_move(token)
            except MoveError as exc:
                self._say(f"存档对局还原失败: {exc}")
                self.suspended = True
                return
            mover = self.current_player
            self.moves.append(canonical)
            self.last_move = (mover, record)
            self.switch_player()

    def run(self):
        self._say("输入坐标走子，输入 help 查看命令。")
        while not self.finished and not self.suspended:
            self._say(self.render())
            self._say(f"当前走棋方: {self.current_player.name}")
            try:
                text = self.input_func("> ")
            except (EOFError, KeyboardInterrupt):
                self.suspend()
                break
            self.process_command(text)
        return self.winner

    def process_command(self, text):
        command = (text or "").strip().lower()
        if not command:
            return
        if command in ("undo", "悔棋"):
            self.undo()
        elif command in ("giveup", "forfeit", "resign", "认输"):
            self.forfeit()
        elif command in ("save", "quit", "exit", "保存退出"):
            self.suspend()
        elif command == "tip":
            self.show_tip()
        elif command in ("help", "?"):
            self._say(HELP_TEXT)
        else:
            self.play_move(text)

    def play_move(self, text):
        mover = self.current_player
        try:
            canonical, record = self._apply_move(text)
        except MoveError as exc:
            self._say(f"走子失败: {exc}")
            return False
        self.moves.append(canonical)
        self.last_move = (mover, record)
        self._log(f"{mover.name} plays {canonical}")
        won = self._is_winning_move(record)
        self.switch_player()
        if won:
            self._finish(mover)
            return True
        if len(self.moves) % SAVE_INTERVAL == 0:
            self.save_progress()
        return True

    def undo(self):
        """Undo only the most recent move."""
        if self.last_move is None:
            self._say("没有可以悔的棋（只能撤销上一步）。")
            return False
        mover, record = self.last_move
        self._revert_move(record)
        self.moves.pop()
        self.last_move = None
        self.current_player = mover
        self._log(f"{mover.name} undo")
        self.save_progress()
        self._say(f"已悔棋：撤销 {mover.name} 的上一步。")
        return True

    def forfeit(self):
        loser = self.current_player
        winner = self.opponent_of(loser)
        self._log(f"{loser.name} forfeits")
        self._finish(winner)
        return winner

    def suspend(self):
        if self.finished:
            return
        self.save_progress()
        self.suspended = True
        self._log("battle suspended and saved")
        self._say("对局已保存，可在 Continue Battle 中继续。")

    def _finish(self, winner):
        self.winner = winner
        self.finished = True
        self.last_move = None
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.moves),
                " ".join(self.moves),
            )
        self._log(f"battle finished, winner: {winner.name if winner else 'none'}")
        if winner is not None:
            self._say(f"对局结束！胜者：{winner.name}")
