"""Shared battle-session logic: database records, move caching every 5 moves,
undo of the last move, forfeit, operation logs and abnormal-exit recovery."""
import time

FLUSH_INTERVAL = 5


class BaseGame:
    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.suspended = False
        self.winner = None
        self.result_reason = ""
        self.current_player = player1
        self.history = []
        self.operation_log = []
        self._undo_available = False

    # ------------------------------------------------------------ helpers
    def _player_by_id(self, player_id):
        if player_id == self.player2.player_id:
            return self.player2
        return self.player1

    def _opponent(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _record_operation(self, text):
        self.operation_log.append((int(time.time()), text))
        if self.game_id is not None:
            self.db.log_operation(self.game_id, text)

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
            self._record_operation("开始对局")

    def _flush_moves(self):
        if self.game_id is None:
            return
        moves = [(i + 1, e["player_id"], e["position"]) for i, e in enumerate(self.history)]
        self.db.save_moves(self.game_id, moves)

    def _after_change(self, force=False):
        if self.game_id is None:
            return
        if force or self.finished or len(self.history) % FLUSH_INTERVAL == 0:
            self._flush_moves()

    def _sync_config(self):
        if self.finished or self.game_id is None:
            self.config.set_unfinished_battle(None)
        else:
            self.config.set_unfinished_battle({
                "game_type": self.GAME_TYPE,
                "game_id": self.game_id,
                "player1_id": self.player1.player_id,
                "player2_id": self.player2.player_id,
            })
        self.config.save()

    def _finish(self, winner, reason):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self.end_time = int(time.time())
        self._undo_available = False
        if self.game_id is not None:
            self._flush_moves()
            winner_id = winner.player_id if winner is not None else None
            sequence = " ".join(e["position"] for e in self.history)
            self.db.finish_game(self.game_id, winner_id, self.end_time, len(self.history), sequence)
            self.db.set_result_reason(self.game_id, reason)
        self._record_operation(f"对局结束：{reason}")

    # ---------------------------------------------------------- lifecycle
    def start(self):
        self._ensure_record()
        return self.play()

    def resume(self, game_id):
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError(f"对局 {game_id} 不存在")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.history = []
        self.finished = False
        self.current_player = self.player1
        for _move_no, player_id, position in self.db.get_moves(game_id):
            self._replay_move(player_id, position)
        self._undo_available = False
        self._record_operation("恢复对局")
        self._sync_config()

    def play(self, input_func=input):
        self._ensure_record()
        self.suspended = False
        self._sync_config()
        print(f"\n【{self.GAME_NAME}】{self.player1.name} vs {self.player2.name}（输入 help 查看命令）")
        try:
            while not self.finished and not self.suspended:
                self.show()
                try:
                    text = input_func(self._prompt())
                except EOFError:
                    text = "quit"
                message = self.handle_command(text)
                if message:
                    print(message)
            if self.finished:
                self.show()
                winner_text = self.winner.name if self.winner is not None else "平局"
                print(f"对局结束：{self.result_reason}，胜者：{winner_text}")
        except KeyboardInterrupt:
            print("\n检测到中断，对局已保存。")
            self.suspended = True
        finally:
            self._flush_moves()
            self._sync_config()
        return "finished" if self.finished else "suspended"

    # ------------------------------------------------------------ actions
    def undo(self):
        if self.finished:
            return "对局已结束，无法悔棋。"
        if not self._undo_available or not self.history:
            return "只能撤销上一步操作。"
        entry = self.history.pop()
        self._revert(entry)
        self.current_player = self._player_by_id(entry["player_id"])
        self._undo_available = False
        self._record_operation("撤销上一步")
        self._after_change(force=True)
        self._sync_config()
        return "已撤销上一步。"

    def forfeit(self):
        if self.finished:
            return "对局已结束。"
        loser = self.current_player
        winner = self._opponent(loser)
        self._finish(winner, f"{loser.name} 认输")
        self._sync_config()
        return f"{loser.name} 认输，{winner.name} 获胜。"

    # ------------------------------------------------- subclass interface
    def _prompt(self):
        return "> "

    def show(self):
        raise NotImplementedError

    def handle_command(self, text):
        raise NotImplementedError

    def _revert(self, entry):
        raise NotImplementedError

    def _replay_move(self, player_id, position):
        raise NotImplementedError
