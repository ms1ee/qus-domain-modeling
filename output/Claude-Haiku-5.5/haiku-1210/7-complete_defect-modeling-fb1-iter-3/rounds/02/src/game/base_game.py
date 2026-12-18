"""Shared battle-session logic (turns, undo, forfeit, persistence) for board games."""

import time
from collections import namedtuple

from data.cache import BattleLogCache
from game.display import normalize_style

MoveRecord = namedtuple("MoveRecord", ["text", "undo_data", "mover"])

RESULT_SUSPENDED = "suspended"
RESULT_FINISHED = "finished"


class BaseGame:
    """Common flow for a two-player board game.

    Subclasses implement: side_name, render, try_move_text, revert_move
    and may override show_tip and command_help.
    """

    game_type = ""
    cache_flush_interval = 5
    command_help = (
        "命令: 直接输入走法 | undo 撤销上一手 | forfeit 认输 | "
        "save 保存并退出 | help 帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.history = []
        self.side = 0
        self.finished = False
        self.winner_side = None
        self.victory_result = None
        self.forfeited = False
        self.undo_ready = False
        self.cache = BattleLogCache(self.cache_flush_interval)
        self._replaying = False

    # ------------------------------------------------------------ properties
    @property
    def display_style(self):
        return normalize_style(getattr(self.config, "display_style", "standard"))

    def side_name(self, side):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def try_move_text(self, text):
        raise NotImplementedError

    def revert_move(self, undo_data):
        raise NotImplementedError

    def show_tip(self):
        print("该游戏不支持提示功能。")

    # ------------------------------------------------------------- lifecycle
    def start_new(self):
        """Create the battle record in the database and begin a new game."""
        self.game_id = self.db.create_game_record(
            self.game_type,
            self.player1.player_id,
            self.player2.player_id,
            int(time.time()),
        )
        self.start_time = time.time()
        self._log("start", f"{self.game_type} battle started: {self.player1.name} vs {self.player2.name}")
        return self.game_id

    def resume(self, game_id, move_sequence):
        """Restore an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        self.start_time = time.time()
        self._replaying = True
        try:
            for token in move_sequence.split():
                ok, message = self.try_move_text(token)
                if not ok or self.finished:
                    raise ValueError(f"无法恢复第 {len(self.history) + 1} 手 {token}: {message}")
        finally:
            self._replaying = False
        self.cache.mark_flushed()
        self._log("resume", f"battle resumed after {len(self.history)} moves")

    def play(self):
        """Interactive loop. Returns RESULT_FINISHED or RESULT_SUSPENDED."""
        if self.game_id is None:
            raise RuntimeError("battle has not been started or resumed")
        print(self.command_help)
        while not self.finished:
            self.show_board()
            player = self.players[self.side]
            try:
                raw = input(f"[{self.side_name(self.side)} {player.name}] 请输入走法或命令: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return RESULT_SUSPENDED
            if not raw:
                continue
            command = raw.lower()
            if command in ("save", "quit", "exit", "q"):
                self.suspend()
                print("对局已保存为未完成状态，可通过 Continue Battle 恢复。")
                return RESULT_SUSPENDED
            if command == "undo":
                self.undo_last_move()
            elif command in ("forfeit", "giveup", "resign"):
                self.forfeit(self.side)
            elif command == "help":
                print(self.command_help)
            elif command == "tip":
                self.show_tip()
            else:
                _, message = self.try_move_text(raw)
                if message:
                    print(message)
        self.show_board()
        print(self.result_summary())
        return RESULT_FINISHED

    def show_board(self):
        print(self.render())

    def result_summary(self):
        if self.winner_side is None:
            return f"对局结束：和棋（{self.victory_result}）。"
        winner = self.players[self.winner_side]
        return f"对局结束：{winner.name} 获胜（{self.victory_result}）。"

    # ---------------------------------------------------------- move handling
    def move_sequence(self):
        return " ".join(record.text for record in self.history)

    def _commit_move(self, text, undo_data, mover):
        """Store a legal move, advance the turn and flush the cache when due."""
        self.history.append(MoveRecord(text, undo_data, mover))
        self.side = 1 - mover
        self.undo_ready = True
        self.cache.register_move()
        if self.cache.should_flush():
            self._flush()

    def undo_last_move(self):
        if not self.history:
            print("当前没有可撤销的落子。")
            return
        if not self.undo_ready:
            print("只能撤销最后一手，且撤销后不能连续撤销。")
            return
        record = self.history.pop()
        self.revert_move(record.undo_data)
        self.side = record.mover
        self.undo_ready = False
        self._log("undo", f"undo move {len(self.history) + 1}: {record.text}")
        self._flush()
        print(f"已撤销上一手 {record.text}。")

    def forfeit(self, side):
        loser = self.players[side]
        self._log("forfeit", f"{loser.name} forfeited")
        self._finish(1 - side, "forfeit", forfeited=True)

    def suspend(self):
        """Persist the current progress; the battle stays unfinished."""
        if self.finished or self.game_id is None:
            return
        self._flush()
        self._log("suspend", f"battle suspended after {len(self.history)} moves")

    # ----------------------------------------------------------- persistence
    def _flush(self):
        if self.game_id is None or self.finished:
            return
        self.db.save_progress(self.game_id, self.move_sequence(), len(self.history))
        self.cache.mark_flushed()

    def _finish(self, winner_side, victory_result, forfeited=False):
        if self.finished:
            return
        self.finished = True
        self.winner_side = winner_side
        self.victory_result = victory_result
        self.forfeited = forfeited
        winner_id = self.players[winner_side].player_id if winner_side is not None else None
        self.db.finish_game(
            self.game_id,
            winner_id,
            int(time.time()),
            len(self.history),
            self.move_sequence(),
        )
        self.db.update_result_detail(self.game_id, victory_result, forfeited)
        self.cache.mark_flushed()
        self._log("finish", f"result={victory_result}, winner={winner_id}")

    def _log(self, operation_type, description):
        if self.game_id is None or self._replaying:
            return
        self.db.log_operation(self.game_id, operation_type, description, int(time.time()))
