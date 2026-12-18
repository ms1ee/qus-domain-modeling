"""Shared battle-session logic: records, move caching, recovery and operation log."""

import time

PAUSE_COMMANDS = ("pause", "p", "暂停", "保存退出")
FORFEIT_COMMANDS = ("forfeit", "f", "认输")
HELP_COMMANDS = ("help", "h", "帮助")


class BaseGame:
    GAME_TYPE = None
    CACHE_INTERVAL = 5  # flush move data to the database every 5 moves

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.operation_log = []
        self.finished = False
        self.winner = None
        self._unsaved_moves = 0

    @property
    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def current_player(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def _log(self, message):
        entry = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}"
        self.operation_log.append(entry)
        if self.config_manager is not None:
            self.config_manager.append_operation_log(entry)

    def ensure_record(self):
        """Creates the database record for a new battle (once)."""
        if self.game_id is None and not self.finished:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                self.start_time,
            )
            self._log(f"创建对战记录 #{self.game_id}: {self.player1.name} vs {self.player2.name}")

    def restore(self, record):
        """Restores an unfinished battle from its database record by replaying moves."""
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        tokens = record["move_sequence"].split()
        self.replay(tokens)
        self._unsaved_moves = 0
        self._log(f"恢复对战 #{self.game_id}，已重放 {len(tokens)} 手")

    def replay(self, tokens):
        raise NotImplementedError

    def _record_move(self, token):
        self.moves.append(token)
        self._unsaved_moves += 1
        if self._unsaved_moves >= self.CACHE_INTERVAL:
            self.flush_progress()

    def flush_progress(self):
        if self.game_id is None or self.finished:
            return
        self.db_manager.update_game_progress(self.game_id, len(self.moves), " ".join(self.moves))
        self._unsaved_moves = 0

    def suspend(self):
        """Saves unfinished battle progress so it can be continued later."""
        if self.game_id is not None and not self.finished:
            self.flush_progress()
            self._log(f"对战 #{self.game_id} 暂存")
            print("对战进度已保存，可通过「继续对战」恢复。")

    def finish(self, winner):
        self.winner = winner
        self.finished = True
        if self.game_id is None:
            self.ensure_record()
        winner_id = winner.player_id if winner is not None else None
        self.db_manager.finish_game(
            self.game_id,
            winner_id,
            time.time(),
            len(self.moves),
            " ".join(self.moves),
        )
        self._unsaved_moves = 0
        if winner is not None:
            self._log(f"对战 #{self.game_id} 结束，胜者: {winner.name}")
        else:
            self._log(f"对战 #{self.game_id} 结束，平局")

    def _announce_result(self):
        if self.winner is not None:
            print(f"对战结束！胜者：{self.winner.name}")
        elif self.finished:
            print("对战结束，平局。")
