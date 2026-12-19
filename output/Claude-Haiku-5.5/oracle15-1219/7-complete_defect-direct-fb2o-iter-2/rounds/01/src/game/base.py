"""Shared battle flow: turn handling, undo, forfeit, caching, recovery and the interactive loop."""
import time

FLUSH_INTERVAL = 5


class BaseGame:
    """Base class for two-player board games.

    Subclasses implement: render, _execute, _undo_board, _check_victory,
    and optionally _is_draw, _tip, _help_text.
    """

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.moves = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.current = 0  # 0 -> player1 to move, 1 -> player2 to move
        self.finished = False
        self.winner = None
        self._undo_allowed = False
        self._last_action = None

    # ----- identity helpers -----
    def player_of(self, index):
        return self.player1 if index == 0 else self.player2

    def current_player(self):
        return self.player_of(self.current)

    def opponent_player(self):
        return self.player_of(1 - self.current)

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style() or "standard"

    def _log(self, action, detail=""):
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.add_operation_log(self.game_id, action, detail)

    # ----- lifecycle -----
    def start_new(self):
        if self.game_id is not None:
            return
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", f"{self.player1.name} vs {self.player2.name}")

    def resume(self, record):
        """Restore an unfinished game from a stored record by replaying its moves."""
        self.game_id = record.game_id
        self.start_time = record.start_time
        self.moves = []
        self.current = 0
        self.finished = False
        self.winner = None
        self._undo_allowed = False
        for token in record.moves_list():
            canonical, _ = self._execute(token)
            if canonical is None:
                raise ValueError(f"对局记录损坏，无法解析走法 {token}")
            self._append_move(canonical, flush=False)
        self._undo_allowed = False
        self._log("resume", f"恢复至第{len(self.moves)}手")

    def _append_move(self, canonical, flush=True):
        self.moves.append(canonical)
        self.current = 1 - self.current
        self._undo_allowed = True
        if flush and len(self.moves) % FLUSH_INTERVAL == 0:
            self.flush()

    def flush(self):
        """Cache the current move list to the database."""
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.moves), " ".join(self.moves))

    def finish(self, winner):
        """End the game. winner is a Player or None (draw)."""
        if self.finished:
            return
        if self.game_id is None:
            self.start_new()
        self.finished = True
        self.winner = winner
        self.end_time = int(time.time())
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner else None,
            self.end_time,
            len(self.moves),
            " ".join(self.moves),
        )
        self._log("finish", f"winner={winner.name if winner else 'draw'}")

    # ----- player actions -----
    def play_move(self, text):
        """Try to play a move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        if self.game_id is None:
            self.start_new()
        mover_index = self.current
        canonical, message = self._execute(text)
        if canonical is None:
            return False, message
        self._append_move(canonical)
        self._log("move", f"{self.player_of(mover_index).name}:{canonical}")
        if self._check_victory():
            self.finish(self.player_of(mover_index))
        elif self._is_draw():
            self.finish(None)
        return True, message

    def undo(self):
        """Undo only the last move. Returns (success, message)."""
        if self.finished or not self.moves or not self._undo_allowed:
            return False, "当前只能撤销上一步（且只能撤销一次）。"
        last = self.moves.pop()
        self._undo_board()
        self.current = 1 - self.current
        self._undo_allowed = False
        self.flush()
        self._log("undo", last)
        return True, f"已撤销上一步: {last}"

    def forfeit(self):
        """The player to move resigns; the opponent wins."""
        if self.finished:
            return
        if self.game_id is None:
            self.start_new()
        resigning = self.current_player()
        self._log("forfeit", resigning.name)
        self.finish(self.opponent_player())

    # ----- interactive loop -----
    def run(self):
        """Interactive battle loop. Returns the winner Player, None for draw/paused."""
        self.start_new()
        try:
            while not self.finished:
                self.render()
                try:
                    raw = input(f"[{self.current_player().name}] 请输入指令(h为帮助): ")
                except EOFError:
                    return self._pause()
                command = raw.strip().lower()
                if command == "":
                    continue
                if command == "q":
                    return self._pause()
                if command == "h":
                    print(self._help_text())
                elif command == "u":
                    _, message = self.undo()
                    print(message)
                elif command == "f":
                    confirm = input("确认认输吗？(y/n): ").strip().lower()
                    if confirm == "y":
                        self.forfeit()
                elif command == "t":
                    print(self._tip())
                else:
                    ok, message = self.play_move(raw.strip())
                    if not ok:
                        print(f"[错误] {message}")
                    elif message:
                        print(f"[提示] {message}")
        except KeyboardInterrupt:
            print("\n检测到异常中断，正在保存对局进度...")
            self.flush()
            return None
        self.render()
        if self.winner is not None:
            print(f"对局结束，胜者：{self.winner.name}")
        else:
            print("对局结束，和棋。")
        return self.winner

    def _pause(self):
        self.flush()
        print("对局已暂停并保存，可通过【继续对局】恢复。")
        return None

    # ----- hooks for subclasses -----
    def render(self):
        raise NotImplementedError

    def _execute(self, text):
        """Validate and apply a move for the side to move.

        Returns (canonical_notation, message) on success, or (None, error_message).
        Must record enough state in self._last_action for _undo_board.
        """
        raise NotImplementedError

    def _undo_board(self):
        raise NotImplementedError

    def _check_victory(self):
        raise NotImplementedError

    def _is_draw(self):
        return False

    def _tip(self):
        return "当前对局类型不支持提示。"

    def _help_text(self):
        return "输入走法落子；u 撤销上一步；f 认输；q 暂停并保存；h 帮助"
