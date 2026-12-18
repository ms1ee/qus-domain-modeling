"""Common battle flow shared by all board games: persistence, caching, recovery and loop."""

import time

CACHE_INTERVAL = 5
QUIT_COMMANDS = ("exit", "quit", "q", "back")


class BaseGame:
    """Base class. Constructing a game neither starts it nor reads input."""

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        if player1 is None or player2 is None:
            raise ValueError("必须指定两名玩家")
        if player1.player_id == player2.player_id:
            raise ValueError("两名玩家不能相同")
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.current_player = player1
        self.battle_id = None
        self.start_time = None
        self.end_time = None
        self.winner = None
        self.result = None
        self.finished = False
        self.move_history = []
        self.operation_log = []
        self._persist = True

    # ------------------------------------------------------ queries
    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def total_moves(self):
        return sum(1 for move in self.move_history if not move["undone"])

    def move_sequence(self):
        return " ".join(m["notation"] for m in self.move_history if not m["undone"])

    def _can_persist(self):
        return self._persist and self.db_manager is not None and self.battle_id is not None

    # ---------------------------------------------------- lifecycle
    def start(self):
        if self.battle_id is not None:
            return
        self.start_time = time.time()
        if self._persist and self.db_manager is not None:
            self.battle_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self.record_operation("start", f"开始对局: {self.player1.name} vs {self.player2.name}")

    def restore(self, battle_id, move_sequence, start_time=None):
        """Rebuilds the in-memory game from a stored move sequence (crash recovery)."""
        self.battle_id = battle_id
        self.start_time = start_time
        self._persist = False
        try:
            for token in (move_sequence or "").split():
                if self.finished:
                    break
                if not self._execute_notation(token):
                    raise ValueError(f"无法还原走法 {token}")
        finally:
            self._persist = True
        self.record_operation("resume", "从保存的记录恢复对局")

    def record_operation(self, operation_type, description):
        timestamp = time.time()
        self.operation_log.append({
            "operation_type": operation_type,
            "timestamp": timestamp,
            "description": description,
        })
        if self._can_persist():
            self.db_manager.add_operation_log(self.battle_id, operation_type, description, timestamp)

    def record_move(self, entry):
        entry.setdefault("undone", False)
        self.move_history.append(entry)
        if self._can_persist() and self.total_moves() % CACHE_INTERVAL == 0:
            self.flush()

    def flush(self):
        """Writes the cached move sequence to the database."""
        if self._can_persist():
            self.db_manager.update_game_progress(
                self.battle_id, self.total_moves(), self.move_sequence()
            )

    def suspend(self):
        if self.finished:
            return
        self.flush()
        self.record_operation("suspend", "玩家保存并退出对局")
        print("对局已保存，可在主菜单中选择 [2] 继续对局 恢复。")

    def finish(self, winner, result=None):
        if self.finished:
            return
        if self.battle_id is None and self._persist and self.db_manager is not None:
            self.start()
        self.finished = True
        self.winner = winner
        self.end_time = time.time()
        self.result = result or ("draw" if winner is None else "win")
        winner_name = winner.name if winner is not None else "无"
        self.record_operation("finish", f"对局结束({self.result})，胜者: {winner_name}")
        if self._can_persist():
            self.db_manager.finish_game(
                self.battle_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                self.total_moves(),
                self.move_sequence(),
                self.result,
            )

    def forfeit(self):
        if self.finished:
            return
        answer = input("确认认输? (y/n): ").strip().lower()
        if answer not in ("y", "yes"):
            print("已取消认输。")
            return
        loser = self.current_player
        winner = self.opponent_of(loser)
        self.record_operation("forfeit", f"{loser.name} 认输")
        self.finish(winner, "forfeit")
        print(f"{loser.name} 认输，{winner.name} 获胜！")

    # ---------------------------------------------------- game loop
    def run(self):
        if self.finished:
            print("该对局已结束。")
            return
        if self.battle_id is None:
            self.start()
        print(f"\n***** {self.GAME_NAME}对局 *****")
        print(f"{self.player1.name} vs {self.player2.name}")
        print("输入 help 查看命令，输入 exit 保存并返回主菜单。")
        while not self.finished:
            self.render()
            try:
                text = input(self.prompt_text()).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return
            if not text:
                continue
            command = text.lower()
            if command in QUIT_COMMANDS:
                self.suspend()
                return
            if command == "help":
                print(self.help_text())
            elif command == "undo":
                self.undo()
            elif command == "forfeit":
                self.forfeit()
            elif command == "tip":
                self.show_tip()
            else:
                self.handle_move(text)

    # ------------------------------------------------ overridable hooks
    def render(self):
        raise NotImplementedError

    def prompt_text(self):
        return f"{self.current_player.name} > "

    def help_text(self):
        return "输入走法；exit 保存并返回主菜单。"

    def handle_move(self, text):
        raise NotImplementedError

    def undo(self):
        print("当前棋种不支持悔棋。")

    def show_tip(self):
        print("当前棋种暂无提示功能。")

    def _execute_notation(self, token):
        raise NotImplementedError
