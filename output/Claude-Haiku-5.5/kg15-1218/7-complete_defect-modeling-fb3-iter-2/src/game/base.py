"""Shared battle engine: input loop, persistence, undo, forfeit and operation logs."""

import time

SNAPSHOT_INTERVAL = 5


class BattleGame:
    """Base class for two-player board games. Subclasses implement the rule hooks."""

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = self.create_board()
        self.game_id = None
        self.start_time = None
        self.move_tokens = []
        self.turn = 0  # 0 -> player1 to move, 1 -> player2 to move
        self.finished = False
        self.winner = None
        self.suspended = False
        self._last_move = None  # (move, info, mover_turn) for undo of the last move only

    # ------------------------------------------------------------ hooks
    def create_board(self):
        raise NotImplementedError

    def color_for_turn(self, turn):
        raise NotImplementedError

    def side_label(self, turn):
        return "先手" if turn == 0 else "后手"

    def parse_input(self, text):
        raise NotImplementedError

    def token_to_move(self, token):
        return self.parse_input(token)

    def move_token(self, move):
        raise NotImplementedError

    def is_legal(self, move):
        raise NotImplementedError

    def apply_move(self, move):
        raise NotImplementedError

    def revert_move(self, move, info):
        raise NotImplementedError

    def check_victory(self, move):
        return False

    def board_full(self):
        return False

    def player_has_moves(self, turn):
        return True

    def warnings(self, move):
        return []

    def tip(self):
        return None

    def format_error_message(self):
        return "输入格式错误，请重新输入。"

    def help_text(self):
        return ("指令: 输入走法落子 | undo/悔棋(仅撤销上一步) | forfeit/认输 | "
                "tip/提示 | save/保存退出 | help/帮助")

    def render(self):
        return self.board.render(self.config.get_display_style())

    # ------------------------------------------------------------ helpers
    def current_player(self):
        return self.player1 if self.turn == 0 else self.player2

    def opponent_player(self):
        return self.player2 if self.turn == 0 else self.player1

    def _status_text(self):
        return (f"第 {len(self.move_tokens) + 1} 手 | 轮到 {self.current_player().name}"
                f"（{self.side_label(self.turn)}）")

    def _log(self, operation_type, description):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, time.time(), description)

    def _persist(self, snapshot=False):
        if self.game_id is None:
            return
        sequence = " ".join(self.move_tokens)
        self.db.update_game_progress(self.game_id, len(self.move_tokens), sequence)
        if snapshot:
            self.db.save_snapshot(self.game_id, len(self.move_tokens), time.time(), sequence)

    def _commit(self, move, token):
        mover_turn = self.turn
        info = self.apply_move(move)
        self.move_tokens.append(token)
        self._last_move = (move, info, mover_turn)
        self.turn ^= 1
        return info

    # ------------------------------------------------------------ lifecycle
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", f"{self.GAME_NAME}对局开始: {self.player1.name} vs {self.player2.name}")

    def load_moves(self, game_id, start_time, tokens):
        """Restore a battle by replaying the recorded move tokens."""
        self.game_id = game_id
        self.start_time = start_time
        self.board = self.create_board()
        self.move_tokens = []
        self.turn = 0
        self.finished = False
        self.winner = None
        self._last_move = None
        for index, token in enumerate(tokens, 1):
            move = self.token_to_move(token)
            if move is None or not self.is_legal(move):
                raise ValueError(f"第{index}手 '{token}' 无法还原")
            self._commit(move, token)

    def run(self):
        """Run the interactive loop. Returns True if the battle finished."""
        if self.game_id is None:
            self.start_new()
        print(f"\n===== {self.GAME_NAME}对局: {self.player1.name} vs {self.player2.name} =====")
        print(self.help_text())
        try:
            while not self.finished and not self.suspended:
                print()
                print(self.render())
                print(self._status_text())
                text = input("请输入指令: ").strip()
                if text:
                    self._handle_input(text)
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常中断，正在保存对局进度...")
            self.suspend()
        except Exception:
            self.suspend()
            raise
        return self.finished

    def suspend(self):
        """Save progress of an unfinished battle (recovery point)."""
        if self.finished or self.game_id is None:
            return
        self._persist(snapshot=True)
        self._log("suspend", "保存退出，对局未完成")
        self.suspended = True
        print("对局进度已保存，可通过「继续对局」恢复。")

    def _handle_input(self, text):
        command = text.lower()
        if command in ("help", "帮助", "?"):
            print(self.help_text())
        elif command in ("undo", "悔棋"):
            self._undo()
        elif command in ("forfeit", "resign", "认输"):
            self._forfeit()
        elif command in ("save", "exit", "保存退出", "退出"):
            self.suspend()
        elif command in ("tip", "提示"):
            message = self.tip()
            print(message if message else "本游戏暂不提供提示。")
        else:
            move = self.parse_input(text)
            if move is None:
                print(self.format_error_message())
            elif not self.is_legal(move):
                print("该走法不合法，请重新输入。")
            else:
                self._play(move)

    def _play(self, move):
        mover = self.current_player()
        token = self.move_token(move)
        self._commit(move, token)
        self._log("move", f"{mover.name} 走子 {token}（第{len(self.move_tokens)}手）")
        for message in self.warnings(move):
            print(message)
        if self.check_victory(move):
            self._finish(mover, f"{mover.name} 获胜！")
        elif self.board_full():
            self._finish(None, "棋盘已满，平局。")
        elif not self.player_has_moves(self.turn):
            self._finish(mover, f"对方无子可动，{mover.name} 获胜！")
        elif len(self.move_tokens) % SNAPSHOT_INTERVAL == 0:
            self._persist(snapshot=True)

    def _undo(self):
        if self._last_move is None:
            print("没有可撤销的步骤（仅支持撤销最后一步）。")
            return
        move, info, mover_turn = self._last_move
        token = self.move_tokens.pop()
        self.revert_move(move, info)
        self.turn = mover_turn
        self._last_move = None
        self._log("undo", f"撤销最后一步 {token}")
        self._persist(snapshot=False)
        print("已悔棋。")

    def _forfeit(self):
        loser = self.current_player()
        winner = self.opponent_player()
        self._finish(winner, f"{loser.name} 认输，{winner.name} 获胜！")

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.db.finish_game(
            self.game_id,
            winner.player_id if winner else None,
            time.time(),
            len(self.move_tokens),
            " ".join(self.move_tokens),
        )
        self._log("finish", reason)
        print(reason)
