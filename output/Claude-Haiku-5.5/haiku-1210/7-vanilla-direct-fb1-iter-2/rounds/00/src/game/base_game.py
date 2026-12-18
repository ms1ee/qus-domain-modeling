"""Shared battle flow used by all board games."""
import time

CACHE_INTERVAL = 5
DRAW_TEXT = "和棋"


class BaseGame:
    """Common match state: turns, move history, undo, forfeit, persistence and the input loop.

    Subclasses implement the rule-specific hooks:
    _create_board, _try_move, _revert_move, render, turn_label, help_text, tip_text.
    """

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.players = [player1, player2]
        self.current_index = 0
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []
        self.history = []
        self.can_undo = False
        self.finished = False
        self.draw = False
        self.winner = None
        self.operation_log = []
        self.board = self._create_board()

    # ----- hooks for subclasses -----
    def _create_board(self):
        raise NotImplementedError

    def _try_move(self, text):
        raise NotImplementedError

    def _revert_move(self, info):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def turn_label(self):
        raise NotImplementedError

    def help_text(self):
        raise NotImplementedError

    def tip_text(self):
        return "本游戏暂不提供提示。"

    # ----- state helpers -----
    @property
    def current_player(self):
        return self.players[self.current_index]

    @property
    def opponent(self):
        return self.players[1 - self.current_index]

    @property
    def move_sequence(self):
        return " ".join(self.moves)

    def _board_style(self):
        if self.config is None:
            return "standard"
        return self.config.get_board_style()

    def result_text(self):
        if self.winner is not None:
            return f"{self.winner.name} 获胜"
        if self.draw:
            return DRAW_TEXT
        return "进行中"

    def log(self, message):
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {message}")
        if self.config is not None:
            self.config.append_log(f"[{self.GAME_TYPE}#{self.game_id}] {message}")

    # ----- lifecycle -----
    def start(self):
        """Creates the database record for this battle (only once)."""
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                int(self.start_time),
            )
            self.log(f"对局开始：{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def _commit_move(self, text, info):
        """Records an applied move, caches progress every 5 moves, and passes the turn."""
        self.moves.append(text)
        self.history.append(info)
        self.can_undo = True
        self.log(f"第{len(self.moves)}手: {self.current_player.name} {text}")
        if self.game_id is not None and len(self.moves) % CACHE_INTERVAL == 0:
            self.db.save_progress(self.game_id, self.move_sequence, len(self.moves), "ongoing")
        if not self.finished:
            self.current_index = 1 - self.current_index

    def undo(self):
        """Undoes only the last move, and only once in a row."""
        if self.finished:
            return False, "对局已经结束，无法悔棋。"
        if not self.moves:
            return False, "当前没有可撤销的步。"
        if not self.can_undo:
            return False, "只能撤销最后一步，且不能连续撤销。"
        info = self.history.pop()
        text = self.moves.pop()
        self._revert_move(info)
        self.current_index = 1 - self.current_index
        self.can_undo = False
        self.log(f"撤销最后一步: {text}")
        if self.game_id is not None:
            self.db.save_progress(self.game_id, self.move_sequence, len(self.moves), "ongoing")
        return True, f"已撤销最后一步 {text}。"

    def forfeit(self):
        if self.finished:
            return False, "对局已经结束。"
        loser = self.current_player
        self.winner = self.opponent
        self.finished = True
        self.log(f"{loser.name} 认输")
        self._finalize()
        return True, f"{loser.name} 认输，{self.winner.name} 获胜。"

    def suspend(self):
        """Saves an unfinished battle so it can be continued later."""
        if self.game_id is not None and not self.finished:
            self.db.save_progress(self.game_id, self.move_sequence, len(self.moves), "suspended")
            self.log("对局暂存")

    def _finalize(self):
        if self.end_time is not None:
            return
        self.end_time = time.time()
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner is not None else None
            self.db.finish_game(
                self.game_id,
                winner_id,
                int(self.end_time),
                len(self.moves),
                self.move_sequence,
            )
        self.log(f"对局结束: {self.result_text()}")

    def restore(self, move_texts):
        """Replays saved moves to rebuild the board after an interruption."""
        for text in move_texts:
            ok, msg = self._try_move(text)
            if not ok:
                self.log(f"恢复失败: {text} ({msg})")
                return False
            if self.finished:
                break
        self.can_undo = False
        if self.finished:
            self._finalize()
        return True

    def run(self):
        """Interactive loop for one battle."""
        if self.game_id is None:
            self.start()
        elif not self.finished:
            self.db.save_progress(self.game_id, self.move_sequence, len(self.moves), "ongoing")
        try:
            while not self.finished:
                self.render()
                text = input(
                    f"{self.turn_label()} {self.current_player.name} 请输入指令(h 帮助): "
                ).strip()
                if not text:
                    continue
                cmd = text.lower()
                if cmd in ("q", "quit"):
                    self.suspend()
                    print("对局已保存为未完成状态，返回主菜单。")
                    return
                if cmd in ("h", "help"):
                    print(self.help_text())
                    continue
                if cmd in ("t", "tip"):
                    print(self.tip_text())
                    continue
                if cmd in ("u", "undo"):
                    _, msg = self.undo()
                elif cmd in ("f", "forfeit", "resign"):
                    _, msg = self.forfeit()
                else:
                    _, msg = self._try_move(text)
                print(msg)
            self.render()
            self._finalize()
            print(f"对局结束：{self.result_text()}")
        except (EOFError, KeyboardInterrupt):
            print()
            self.suspend()
            print("检测到中断，对局已保存为未完成状态。")
