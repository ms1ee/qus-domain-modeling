"""Shared battle flow (command loop, persistence, undo, forfeit) for board games."""
import time

QUIT_COMMANDS = {"quit", "exit", "退出", "save", "保存"}
UNDO_COMMANDS = {"undo", "悔棋"}
FORFEIT_COMMANDS = {"forfeit", "resign", "认输"}
TIP_COMMANDS = {"tip", "提示"}
HELP_COMMANDS = {"help", "帮助", "?"}
FLUSH_INTERVAL = 5


class BaseGame:
    GAME_TYPE = None
    HELP_TEXT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.board = None
        self.turn = 0  # index into self.players; player1 moves first
        self.game_id = None
        self.start_time = None
        self.move_tokens = []
        self.operation_log = []
        self.winner = None
        self.finished = False
        self.result_text = ""
        self._result_type = None
        self._last_undo = None
        self._unsaved = 0

    # ----- helpers -----
    @property
    def current_player(self):
        return self.players[self.turn]

    def _side_name(self, turn):
        raise NotImplementedError

    def _log(self, text):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {text}")

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.get_display_style()

    def _print_board(self):
        print(self.board.render(self._style()))

    def _move_sequence(self):
        return ";".join(self.move_tokens)

    def _ensure_record(self):
        if self.game_id is None:
            if self.start_time is None:
                self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("创建对局记录")

    def _flush(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.move_tokens), self._move_sequence())
        self._unsaved = 0

    def _record_move(self, token, undo_data, mover_turn):
        """Register a completed move; caches progress to the DB every FLUSH_INTERVAL moves."""
        self.move_tokens.append(token)
        self._last_undo = {"turn": mover_turn, "data": undo_data}
        self.turn = 1 - mover_turn
        self._unsaved += 1
        if self._unsaved >= FLUSH_INTERVAL:
            self._flush()

    def _conclude(self, winner, text, result_type=None):
        if result_type is None:
            result_type = "draw" if winner is None else "win"
        self.finished = True
        self.winner = winner
        self.result_text = text
        self._result_type = result_type
        self._ensure_record()
        self._save_final()
        self._log(text)

    def _save_final(self):
        self._ensure_record()
        winner_id = self.winner.player_id if self.winner is not None else None
        result_type = self._result_type or ("draw" if self.winner is None else "win")
        self.db.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.move_tokens),
            self._move_sequence(), result_type=result_type,
        )
        self._unsaved = 0

    def _forfeit(self):
        loser = self.current_player
        winner = self.players[1 - self.turn]
        self._conclude(winner, f"{loser.name} 认输，{winner.name} 获胜！", "forfeit")

    def _undo_last(self):
        if self.finished:
            print("对局已结束，无法悔棋。")
            return
        if self._last_undo is None:
            print("没有可撤销的步数（只能撤销最后一步，且每步只能撤销一次）。")
            return
        info = self._last_undo
        self._revert_board(info["data"])
        if self.move_tokens:
            self.move_tokens.pop()
        self.turn = info["turn"]
        self._last_undo = None
        self._flush()
        self._log("悔棋：撤销最后一步")
        print("已撤销最后一步。")

    def suspend(self):
        """Persist the unfinished battle so it can be resumed later."""
        self._ensure_record()
        self._flush()
        self._log("对局中断，已保存")

    def restore(self, game_id, move_sequence, start_time=None):
        """Rebuild an unfinished battle from its stored record."""
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else int(time.time())
        self.move_tokens = []
        tokens = [t.strip() for t in (move_sequence or "").split(";") if t.strip()]
        for index, token in enumerate(tokens, 1):
            if self.finished:
                break
            if not self._apply_token(token):
                raise ValueError(f"第 {index} 步记录无效：{token}")
        self._log(f"从记录恢复对局，共 {len(self.move_tokens)} 步")

    def play(self):
        """Run the interactive command loop until the battle ends or is suspended."""
        self._ensure_record()
        if self.finished:
            self._save_final()
            self._print_board()
            print(self.result_text)
            return
        print(f"对局开始：{self.player1.name} (先手) vs {self.player2.name}")
        print(self.HELP_TEXT)
        while not self.finished:
            self._print_board()
            current = self.current_player
            try:
                raw = input(f"[{self._side_name(self.turn)}] {current.name}，请输入坐标或指令：")
            except (EOFError, KeyboardInterrupt):
                print()
                raw = "quit"
            text = raw.strip()
            command = text.lower()
            if not text:
                continue
            if command in QUIT_COMMANDS:
                self.suspend()
                print("对局已保存为未完成状态，可在“继续对局”中恢复。")
                return
            if command in UNDO_COMMANDS:
                self._undo_last()
                continue
            if command in FORFEIT_COMMANDS:
                self._forfeit()
                continue
            if command in TIP_COMMANDS:
                self._show_tip()
                continue
            if command in HELP_COMMANDS:
                print(self.HELP_TEXT)
                continue
            self._handle_move_input(text)
        self._print_board()
        print(self.result_text)

    # ----- hooks for subclasses -----
    def _handle_move_input(self, text):
        raise NotImplementedError

    def _apply_token(self, token):
        raise NotImplementedError

    def _revert_board(self, undo_data):
        raise NotImplementedError

    def _show_tip(self):
        raise NotImplementedError
