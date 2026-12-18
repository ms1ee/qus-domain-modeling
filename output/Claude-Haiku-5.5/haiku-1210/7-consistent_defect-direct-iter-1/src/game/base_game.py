"""Shared battle flow: state, persistence, move cache, undo, forfeit and the command loop."""
import time

FLUSH_INTERVAL = 5

HELP_TEXT = (
    "可用命令：\n"
    "  坐标/走法  落子或走棋（见棋盘提示的格式）\n"
    "  undo / 撤销  撤销最后一步（仅限一步）\n"
    "  forfeit / 认输  当前玩家认输\n"
    "  quit / 返回  保存对局并返回主菜单\n"
    "  help / 帮助  显示本帮助"
)


class BaseBattle:
    """Common behaviour of all two-player board game battles."""

    GAME_TYPE = ""
    GAME_TITLE = ""
    SIDE_LABELS = {1: "先手", 2: "后手"}

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.started = False
        self.finished = False
        self.current = 1
        self.moves = []
        self.undo_info = None
        self.winner = None
        self.result_reason = ""

    # ----- basic state ---------------------------------------------------
    def player_of_side(self, side):
        return self.player1 if side == 1 else self.player2

    def current_player(self):
        return self.player_of_side(self.current)

    def _switch_turn(self):
        self.current = 2 if self.current == 1 else 1

    def side_label(self, side):
        return self.SIDE_LABELS.get(side, str(side))

    # ----- lifecycle -----------------------------------------------------
    def start(self):
        if self.started:
            return
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self.started = True
        self._save_unfinished()
        self._log("start", f"{self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, tokens):
        """Restore an unfinished battle by replaying its cached move tokens."""
        record = self.db_manager.get_game(game_id)
        if record is None:
            raise ValueError("对局记录不存在")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.started = True
        self.current = 1
        self.moves = []
        self.undo_info = None
        for token in tokens:
            if not self._replay_token(token):
                raise ValueError(f"无法恢复走法 {token}")
            self.moves.append(token)
        self._save_unfinished()

    def _save_unfinished(self):
        if self.game_id is None or self.finished:
            return
        self.config_manager.set_unfinished_battle({
            "game_type": self.GAME_TYPE,
            "game_id": self.game_id,
            "player1_id": self.player1.player_id,
            "player2_id": self.player2.player_id,
        })
        self.config_manager.save()

    def _log(self, operation, detail=""):
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, operation, str(detail))

    def flush_cache(self):
        if self.game_id is None or self.finished:
            return
        self.db_manager.replace_cache(self.game_id, self.moves)

    def _record_move(self, token):
        self.moves.append(token)
        self._log("move", token)
        if len(self.moves) % FLUSH_INTERVAL == 0:
            self.flush_cache()

    def finish(self, side, reason):
        """End the battle. side is 1 / 2 for the winner, or 0/None for no winner."""
        if self.finished:
            return
        self.finished = True
        self.winner = self.player_of_side(side) if side in (1, 2) else None
        self.result_reason = reason
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db_manager.finish_game(
                self.game_id,
                winner_id,
                int(time.time()),
                len(self.moves),
                list(self.moves),
            )
            self._log("finish", reason)
            info = self.config_manager.get_unfinished_battle()
            if info and info.get("game_id") == self.game_id:
                self.config_manager.set_unfinished_battle(None)
                self.config_manager.save()

    def forfeit(self):
        if self.finished:
            return False, "对局已结束"
        loser = self.current_player()
        winner = self.player_of_side(3 - self.current)
        self._log("forfeit", loser.name)
        self.finish(3 - self.current, "forfeit")
        return True, f"{loser.name} 认输，{winner.name} 获胜"

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法撤销"
        if self.undo_info is None or not self.moves:
            return False, "只能撤销最后一步，当前没有可撤销的操作"
        token = self.moves[-1]
        self._undo_last()
        self.moves.pop()
        self.undo_info = None
        self._switch_turn()
        self._log("undo", token)
        self.flush_cache()
        return True, f"已撤销 {token}"

    # ----- hooks for subclasses -----------------------------------------
    def apply_move(self, text):
        raise NotImplementedError

    def _undo_last(self):
        raise NotImplementedError

    def _replay_token(self, token):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def handle_extra_command(self, command):
        """Return True if the subclass handled a game-specific command."""
        return False

    # ----- interaction loop ----------------------------------------------
    def _print_status(self):
        print(f"当前回合：{self.current_player().name}（{self.side_label(self.current)}）")

    def _handle_command(self, raw):
        command = raw.strip().lower()
        if not command:
            return None
        if command in ("q", "quit", "menu", "返回", "退出"):
            return "quit"
        if command in ("h", "help", "帮助"):
            print(HELP_TEXT)
            return None
        if command in ("u", "undo", "撤销", "悔棋"):
            _, message = self.undo()
        elif command in ("f", "forfeit", "giveup", "认输"):
            _, message = self.forfeit()
        elif self.handle_extra_command(command):
            return None
        else:
            _, message = self.apply_move(raw.strip())
        print(message)
        return None

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if not self.started:
            self.start()
        print(f"\n=== {self.GAME_TITLE}：{self.player1.name}（{self.side_label(1)}） "
              f"VS {self.player2.name}（{self.side_label(2)}）===")
        print("输入 help 查看命令。")
        try:
            while not self.finished:
                self.render()
                self._print_status()
                try:
                    raw = input("请输入走法> ")
                except EOFError:
                    raw = "quit"
                if self._handle_command(raw) == "quit":
                    self.flush_cache()
                    print("对局已保存，可在主菜单选择'继续对局'恢复。")
                    return "suspended"
        except KeyboardInterrupt:
            self.flush_cache()
            print("\n对局已保存。")
            return "suspended"
        return "finished"
