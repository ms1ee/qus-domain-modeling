"""Shared battle infrastructure: move history, cached persistence, undo and forfeit."""

import time

CACHE_INTERVAL = 5


class BattleBase:
    """Common state and workflow for a two-player battle."""

    GAME_TYPE = ""
    HELP_TEXT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.history = []
        self.current_index = 0
        self.pending_count = 0
        self.cache_interval = CACHE_INTERVAL
        self.finished = False
        self.winner_index = None
        self.operation_log = []

    # ----- accessors -----
    @property
    def players(self):
        return (self.player1, self.player2)

    def current_player(self):
        return self.players[self.current_index]

    def winner(self):
        if self.winner_index is None:
            return None
        return self.players[self.winner_index]

    def display_style(self):
        if self.config is None:
            return "standard"
        return self.config.get("display_style", "standard")

    # ----- persistence helpers -----
    def _ensure_started(self):
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.log_operation("start", f"开始对局：{self.player1.name} vs {self.player2.name}")

    def log_operation(self, operation_type, details):
        timestamp = time.time()
        self.operation_log.append(
            {"operation_type": operation_type, "timestamp": timestamp, "details": details}
        )
        if self.game_id is not None:
            self.db.log_operation(self.game_id, operation_type, details, timestamp)

    def _push_history(self, position, player_index, undo_info):
        self.history.append({
            "position": position,
            "player_index": player_index,
            "timestamp": time.time(),
            "undo": undo_info,
        })
        self.pending_count += 1
        if self.pending_count >= self.cache_interval:
            self.save_progress()

    def move_records(self):
        return [
            (number + 1, self.players[entry["player_index"]].player_id,
             entry["position"], entry["timestamp"])
            for number, entry in enumerate(self.history)
        ]

    def move_sequence(self):
        return " ".join(entry["position"] for entry in self.history)

    def save_progress(self):
        if self.game_id is None:
            return
        self.db.save_moves(self.game_id, self.move_records())
        self.pending_count = 0

    # ----- game actions -----
    def undo_last_move(self):
        if self.finished:
            return False, "对局已结束，无法撤销"
        if not self.history:
            return False, "当前没有可以撤销的棋步"
        entry = self.history.pop()
        self._undo_apply(entry)
        self.current_index = entry["player_index"]
        self.log_operation("undo", f"撤销 {entry['position']}")
        self.save_progress()
        return True, f"已撤销上一步（{entry['position']}），轮到 {self.current_player().name}"

    def forfeit(self, player_index=None):
        if self.finished:
            return
        loser = self.current_index if player_index is None else player_index
        self.log_operation("forfeit", f"{self.players[loser].name} 认输")
        self.finish_battle(1 - loser)

    def finish_battle(self, winner_index):
        self._ensure_started()
        self.finished = True
        self.winner_index = winner_index
        self.end_time = time.time()
        self.save_progress()
        winner_id = self.players[winner_index].player_id if winner_index is not None else None
        self.db.finish_game(
            self.game_id, winner_id, self.end_time, len(self.history), self.move_sequence()
        )
        result = "平局" if winner_index is None else f"{self.players[winner_index].name} 获胜"
        self.log_operation("finish", f"对局结束：{result}")

    def pause(self):
        if self.finished:
            return
        self._ensure_started()
        self.save_progress()
        self.log_operation("pause", "暂存退出")

    def load_from_database(self, game_id):
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("对局不存在")
        if record["status"] == "finished":
            raise ValueError("该对局已经结束")
        self._reset_board()
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.history = []
        for row in self.db.get_moves(game_id):
            index = 0 if row["player_id"] == self.player1.player_id else 1
            undo_info = self._apply_position(row["position"], index)
            self.history.append({
                "position": row["position"],
                "player_index": index,
                "timestamp": row["timestamp"],
                "undo": undo_info,
            })
        self.current_index = (1 - self.history[-1]["player_index"]) if self.history else 0
        self.pending_count = 0
        self.finished = False
        self.winner_index = None
        return self

    # ----- command handling -----
    def handle_command(self, text):
        command = (text or "").strip()
        upper = command.upper()
        if upper in ("U", "UNDO"):
            return self.undo_last_move()
        if upper in ("F", "FORFEIT"):
            if self.finished:
                return False, "对局已结束"
            loser = self.current_index
            name = self.players[loser].name
            self.forfeit(loser)
            return True, f"{name} 认输，{self.winner().name} 获胜"
        return self.handle_move_command(command)

    def handle_move_command(self, text):
        raise NotImplementedError

    def on_turn_start(self):
        """Hook executed once when the battle loop starts."""

    def render(self):
        raise NotImplementedError

    def help_text(self):
        return self.HELP_TEXT

    def status_text(self):
        return f"当前行棋：{self.current_player().name}  已走 {len(self.history)} 步"

    def result_text(self):
        winner = self.winner()
        if winner is None:
            return "对局结束：平局"
        return f"对局结束：{winner.name} 获胜"

    def play(self, input_func=input, output_func=print):
        """Run the interactive battle loop. Returns the winner Player, or None if paused."""
        if self.finished:
            output_func("对局已结束")
            return self.winner()
        self._ensure_started()
        self.on_turn_start()
        output_func(self.help_text())
        while not self.finished:
            output_func(self.render())
            output_func(self.status_text())
            try:
                raw = input_func("请输入指令> ")
            except EOFError:
                raw = "Q"
            command = (raw or "").strip()
            if not command:
                continue
            upper = command.upper()
            if upper == "Q":
                self.pause()
                output_func("对局已暂存，可在“继续对局”中恢复。")
                return None
            if upper in ("?", "H"):
                output_func(self.help_text())
                continue
            ok, message = self.handle_command(command)
            output_func(message if ok else f"错误：{message}")
        output_func(self.render())
        output_func(self.result_text())
        return self.winner()

    # ----- subclass hooks -----
    def _reset_board(self):
        raise NotImplementedError

    def _apply_position(self, position, index):
        raise NotImplementedError

    def _undo_apply(self, entry):
        raise NotImplementedError
