"""Shared battle lifecycle logic used by every board game."""

import time

from game.recorder import BattleRecorder


class BattleBase:
    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.recorder = None
        self.moves = []
        self.start_time = None
        self.end_time = None
        self.operation_log = []
        self.winner = None
        self.victory_result = None
        self.finished = False

    @property
    def current_player(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def _opponent(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.display_style

    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self.recorder = BattleRecorder(self.db, self.game_id, [])
        self.log_operation("start", f"开始对局: {self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, move_sequence):
        """Restore an unfinished battle by replaying its saved move sequence."""
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("对局不存在")
        notations = [m for m in (move_sequence or "").split(";") if m]
        for index, notation in enumerate(notations, 1):
            if not self._replay_notation(notation):
                raise ValueError(f"第 {index} 步记录无效: {notation}")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.recorder = BattleRecorder(self.db, game_id, self.moves)
        self.log_operation("resume", "从中断处恢复对局")

    def _replay_notation(self, notation):
        raise NotImplementedError

    def log_operation(self, operation_type, description):
        timestamp = time.time()
        self.operation_log.append({
            "operation_type": operation_type,
            "timestamp": timestamp,
            "description": description,
        })
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, description, timestamp)

    def _finish(self, winner, victory_result):
        self.finished = True
        self.winner = winner
        self.victory_result = victory_result
        self.end_time = time.time()
        winner_id = winner.player_id if winner is not None else None
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id, winner_id, self.end_time, len(self.moves),
                ";".join(self.moves), victory_result=victory_result)
        self.log_operation("finish", f"对局结束: {victory_result}")
