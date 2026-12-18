"""Shared battle loop, persistence (5-move cache) and operation logging."""

import time


class BoardGame:
    """Base class for two-player board games.

    Subclasses implement the board-specific hooks:
    _reset_board, _render_board, _make_move, _replay_token,
    _undo_move, _after_move, _warning_text, _tip_text, _side_label, _input_hint.
    Moves are stored as tokens; the full sequence is persisted as a comma separated string.
    """

    GAME_TYPE = ""
    GAME_NAME = ""
    SAVE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.turn = 0
        self.moves = []
        self.can_undo = False
        self.finished = False
        self.winner = None
        self._message = ""
        self._unsaved = 0

    # ------------------------------------------------------------- hooks
    def _reset_board(self):
        raise NotImplementedError

    def _render_board(self):
        raise NotImplementedError

    def _make_move(self, text):
        """Validate and apply a move for the side to move. Returns (token, error)."""
        raise NotImplementedError

    def _replay_token(self, token):
        """Apply a stored move token without changing turn. Returns bool."""
        raise NotImplementedError

    def _undo_move(self):
        raise NotImplementedError

    def _after_move(self):
        """Return 'win', 'draw' or None after the last move was applied."""
        return None

    def _warning_text(self):
        return ""

    def _tip_text(self):
        return "本游戏暂不提供提示。"

    def _side_label(self, index):
        return f"玩家{index + 1}"

    def _input_hint(self):
        return ""

    # ----------------------------------------------------------- helpers
    def _sequence(self):
        return ",".join(self.moves)

    def _input(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return "s"

    def _help_text(self):
        return (f"{self._input_hint()}\n"
                "命令: u 悔棋(仅可悔最后一步)  f 认输  t 提示  s 保存并返回主菜单  h 帮助")

    def _print_board(self):
        print()
        print(f"=== {self.GAME_NAME} 对局 #{self.game_id} ===")
        print(f"棋盘样式: {self.config.style_label()}")
        for line in self._render_board():
            print(line)

    def _show(self):
        self._print_board()
        mover = self.players[self.turn]
        print(f"当前回合: {mover.name} ({self._side_label(self.turn)})  已走步数: {len(self.moves)}")
        if self._message:
            print(self._message)
            self._message = ""

    def _flush(self):
        """Cache the move sequence to the database."""
        self.db.update_move_sequence(self.game_id, self._sequence(), len(self.moves), int(time.time()))
        self._unsaved = 0

    # --------------------------------------------------------- lifecycle
    def _start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._reset_board()
        self.turn = 0
        self.moves = []
        self.can_undo = False
        self.finished = False
        self._unsaved = 0
        self.db.add_operation_log(self.game_id, "START", f"{self.player1.name} vs {self.player2.name}")

    def _restore(self, game_id):
        """Rebuild an unfinished game from its persisted move sequence."""
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("对局不存在")
        if record["status"] != "ongoing":
            raise ValueError("该对局已经结束")
        if record["game_type"] != self.GAME_TYPE:
            raise ValueError("对局类型不匹配")
        if (record["player1_id"] != self.player1.player_id
                or record["player2_id"] != self.player2.player_id):
            raise ValueError("玩家与对局记录不匹配")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self._reset_board()
        tokens = [t for t in record["move_sequence"].split(",") if t]
        self.turn = 0
        for token in tokens:
            if not self._replay_token(token):
                raise ValueError("对局记录损坏，无法恢复")
            self.turn ^= 1
        self.moves = tokens
        self.can_undo = False
        self.finished = False
        self._unsaved = 0
        self.db.add_operation_log(game_id, "RESUME", f"恢复 {len(tokens)} 步")

    def run(self, game_id=None):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        if game_id is None:
            self._start_new()
        else:
            self._restore(game_id)
        while not self.finished:
            self._show()
            raw = self._input(f"[{self.players[self.turn].name}] 请输入操作(h帮助): ")
            if raw == "":
                continue
            low = raw.lower()
            if low in ("s", "save", "q", "quit", "exit"):
                self._suspend()
                return "suspended"
            if low in ("h", "help"):
                print(self._help_text())
                continue
            if low in ("u", "undo"):
                self._do_undo()
                continue
            if low in ("f", "forfeit"):
                if self._input("确认认输吗？(y/n): ").lower() in ("y", "yes", "是"):
                    self._forfeit()
                continue
            if low in ("t", "tip"):
                self._message = self._tip_text()
                continue
            self._try_move(raw)
        return "finished"

    def _try_move(self, text):
        token, error = self._make_move(text)
        if error:
            self._message = error
            return
        mover = self.players[self.turn]
        self.moves.append(token)
        self.can_undo = True
        self._unsaved += 1
        self.db.add_operation_log(self.game_id, "MOVE", f"{mover.name} {token}")
        status = self._after_move()
        warning = self._warning_text()
        self.turn ^= 1
        if status == "win":
            self._finish(mover, reason=f"{mover.name} 获胜！")
        elif status == "draw":
            self._finish(None, reason="棋盘已满，对局平局。")
        else:
            if self._unsaved >= self.SAVE_INTERVAL:
                self._flush()
            self._message = warning

    def _do_undo(self):
        if not self.moves:
            self._message = "当前没有可悔的棋步。"
            return
        if not self.can_undo:
            self._message = "只能悔棋一步，上一步之前的棋步不可撤销。"
            return
        self._undo_move()
        token = self.moves.pop()
        self.turn ^= 1
        self.can_undo = False
        self.db.add_operation_log(self.game_id, "UNDO", token)
        self._flush()
        self._message = f"已悔棋: {token}"

    def _forfeit(self):
        loser = self.players[self.turn]
        winner = self.players[self.turn ^ 1]
        self.db.add_operation_log(self.game_id, "FORFEIT", loser.name)
        self._finish(winner, forfeit=True, reason=f"{loser.name} 认输，{winner.name} 获胜！")

    def _suspend(self):
        self._flush()
        self.db.add_operation_log(self.game_id, "SUSPEND", f"{len(self.moves)} 步")
        print("对局已保存，可在 '2. Continue Battle' 中恢复。")

    def _finish(self, winner, forfeit=False, reason=""):
        self.finished = True
        self.winner = winner
        end_time = int(time.time())
        self.db.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            end_time,
            len(self.moves),
            self._sequence(),
        )
        if forfeit:
            self.db.set_result_type(self.game_id, "forfeit")
        self._unsaved = 0
        self.db.add_operation_log(self.game_id, "FINISH", reason)
        self._print_board()
        print(reason)
