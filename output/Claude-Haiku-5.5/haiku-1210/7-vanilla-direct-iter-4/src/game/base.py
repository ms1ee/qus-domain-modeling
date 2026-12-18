"""Shared battle flow for board games: move handling, undo, persistence, recovery."""
import time

DRAW = "draw"


class BoardGame:
    GAME_TYPE = ""
    GAME_NAME = ""
    CACHE_INTERVAL = 5
    SIDE_NAMES = ("先手", "后手")
    HELP_TEXT = (
        "命令: undo/悔棋 (悔棋一步) | forfeit/认输 | save/退出 (保存并返回) | "
        "log/日志 (操作记录) | help/帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.moves = []
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.suspended = False
        self.winner = None
        self.result = None
        self.undo_available = False
        self._undo_token = None

    # ----- basic state -----
    @property
    def players(self):
        return (self.player1, self.player2)

    @property
    def turn_index(self):
        """0 for the first player (black / red), 1 for the second."""
        return len(self.moves) % 2

    def current_player(self):
        return self.players[self.turn_index]

    @property
    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def log(self, text):
        self.operation_log.append((time.strftime("%H:%M:%S"), text))

    def _save_pointer(self):
        if self.config_manager is None or self.game_id is None:
            return
        self.config_manager.set_unfinished_battle({
            "game_id": self.game_id,
            "game_type": self.GAME_TYPE,
            "player1_id": self.player1.player_id,
            "player2_id": self.player2.player_id,
        })

    def _persist_progress(self, force=False):
        if self.game_id is None or self.finished:
            return
        if force or len(self.moves) % self.CACHE_INTERVAL == 0:
            self.db_manager.update_game_moves(self.game_id, len(self.moves), " ".join(self.moves))

    @staticmethod
    def _confirm(prompt):
        return input(prompt).strip().lower() in ("y", "yes", "是")

    # ----- abstract hooks -----
    def render(self):
        raise NotImplementedError

    def _parse_move(self, text):
        raise NotImplementedError

    def _format_move(self, parsed):
        raise NotImplementedError

    def _move_error(self, parsed):
        raise NotImplementedError

    def _apply_move(self, parsed):
        """Mutates the board. Returns an undo token."""
        raise NotImplementedError

    def _revert_move(self, parsed, token):
        raise NotImplementedError

    def _outcome_after_move(self, parsed):
        """Called after the move was appended. Returns winner index, DRAW, or None."""
        raise NotImplementedError

    def _warnings_after_move(self, parsed):
        return []

    def handle_extra_command(self, command):
        return False

    # ----- lifecycle -----
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._save_pointer()
        self.log("对局开始")

    def resume(self, game_id):
        row = self.db_manager.get_game(game_id)
        if row is None or row["status"] != "ongoing":
            raise ValueError("该对局不存在或已结束")
        self.game_id = game_id
        self.start_time = row["start_time"]
        sequence = row["move_sequence"].split() if row["move_sequence"] else []
        for text in sequence:
            parsed = self._parse_move(text)
            if parsed is None:
                raise ValueError("对局记录损坏，无法恢复")
            if self._move_error(parsed) is not None:
                raise ValueError("对局记录损坏，无法恢复")
            self._apply_move(parsed)
            self.moves.append(text)
        self.undo_available = False
        self.log("恢复对局")
        self._save_pointer()

    def run(self, game_id=None):
        try:
            if game_id is None:
                self.start_new()
            else:
                self.resume(game_id)
        except ValueError as exc:
            print(f"无法开始对局：{exc}")
            return
        print(f"=== {self.GAME_NAME}: {self.player1.name} vs {self.player2.name} ===")
        try:
            self._main_loop()
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，正在保存对局进度...")
            if not self.finished and not self.suspended:
                self.suspend()
        finally:
            if not self.finished and not self.suspended:
                self._persist_progress(force=True)

    def _main_loop(self):
        print("输入 help 查看命令。")
        while not self.finished and not self.suspended:
            print()
            print(self.render())
            player = self.current_player()
            side = self.SIDE_NAMES[self.turn_index]
            last_move = self.moves[-1] if self.moves else "无"
            print(f"第 {len(self.moves)} 手 | 上一手: {last_move}")
            raw = input(f"[{side}] {player.name} 请输入走法: ").strip()
            if not raw:
                continue
            command = raw.lower()
            if command in ("undo", "悔棋"):
                self.undo()
            elif command in ("forfeit", "认输"):
                if self._confirm("确认认输吗? (y/n): "):
                    self.forfeit()
            elif command in ("save", "quit", "exit", "退出", "保存"):
                self.suspend()
            elif command in ("help", "帮助", "?"):
                print(self.HELP_TEXT)
            elif command in ("log", "日志"):
                self._print_log()
            elif self.handle_extra_command(command):
                continue
            else:
                self.make_move(raw)

    def _print_log(self):
        if not self.operation_log:
            print("暂无操作记录。")
            return
        for timestamp, text in self.operation_log[-20:]:
            print(f"[{timestamp}] {text}")

    # ----- actions -----
    def make_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            print("走法格式错误，请重新输入。")
            return False
        error = self._move_error(parsed)
        if error:
            print(error)
            return False
        mover = self.current_player()
        token = self._apply_move(parsed)
        self.moves.append(self._format_move(parsed))
        self._undo_token = token
        self.undo_available = True
        self.log(f"{mover.name} 走子 {self.moves[-1]}")
        for warning in self._warnings_after_move(parsed):
            print(warning)
        outcome = self._outcome_after_move(parsed)
        self._persist_progress()
        if outcome is not None:
            self._finish(outcome)
        return True

    def undo(self):
        if not self.moves:
            print("当前没有可悔的棋。")
            return False
        if not self.undo_available:
            print("只能悔棋一步，且需在对方走子之前使用。")
            return False
        text = self.moves.pop()
        parsed = self._parse_move(text)
        self._revert_move(parsed, self._undo_token)
        self._undo_token = None
        self.undo_available = False
        self.log(f"悔棋: {text}")
        self._persist_progress(force=True)
        print(f"已悔棋: {text}")
        return True

    def forfeit(self):
        loser = self.current_player()
        self.log(f"{loser.name} 认输")
        self._finish(1 - self.turn_index, result="forfeit")

    def suspend(self):
        if self.finished:
            return
        self.suspended = True
        self._persist_progress(force=True)
        self._save_pointer()
        self.log("对局已保存并挂起")
        print("对局已保存，可在主菜单选择“继续对局”恢复。")

    def _finish(self, outcome, result=None):
        if outcome == DRAW:
            winner_player = None
            self.result = "draw"
        else:
            winner_player = self.players[outcome]
            self.result = "win"
        if result:
            self.result = result
        self.winner = winner_player
        self.finished = True
        winner_id = winner_player.player_id if winner_player else None
        self.db_manager.finish_game(
            self.game_id, winner_id, time.time(), len(self.moves), " ".join(self.moves)
        )
        self.db_manager.set_game_result(self.game_id, self.result)
        if self.config_manager is not None:
            self.config_manager.set_unfinished_battle(None)
        if winner_player is None:
            message = "对局结束：和棋。"
        else:
            message = f"对局结束：{winner_player.name} 获胜！"
        self.log(message)
        print(message)
