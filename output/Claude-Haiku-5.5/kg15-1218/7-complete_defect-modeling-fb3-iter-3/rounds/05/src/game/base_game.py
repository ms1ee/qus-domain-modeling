"""Shared battle flow for two-player board games."""

import time

from .battle_cache import BattleCache


class BaseGame:
    """Common battle loop, history, undo/forfeit, persistence and recovery.

    Subclasses implement the rule-specific hooks: side_color, render, _parse_move,
    _validate, _apply, _revert, _check_result and optionally _warnings and _show_tip.
    """

    GAME_TYPE = ""
    BATCH_SIZE = 5
    HELP_TEXT = (
        "指令: <走法> 落子/走子 | u/悔棋 撤销上一步 | f/认输 | "
        "t/提示 | s/保存并退出 | h/帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        if player1 is None or player2 is None:
            raise ValueError("两名玩家必须同时指定")
        if player1.player_id == player2.player_id:
            raise ValueError("两名玩家不能是同一个人")
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.cache = None
        self.history = []
        self.operation_logs = []
        self.turn = 0
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.suspended = False
        self.winner_side = None
        self.result_text = ""
        self.can_undo = False
        self.board = None

    @property
    def player1(self):
        return self.players[0]

    @property
    def player2(self):
        return self.players[1]

    # ----- hooks for subclasses -----
    def side_color(self, side):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def _parse_move(self, text):
        raise NotImplementedError

    def _validate(self, notation):
        raise NotImplementedError

    def _apply(self, notation):
        raise NotImplementedError

    def _revert(self, undo, notation):
        raise NotImplementedError

    def _check_result(self, record):
        raise NotImplementedError

    def _warnings(self, record):
        return []

    def _show_tip(self):
        print("当前对局暂不提供提示。")

    # ----- lifecycle -----
    def start_new(self):
        """Create the battle record in the database and enter the battle loop."""
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE,
            self.players[0].player_id,
            self.players[1].player_id,
            self.start_time,
        )
        self.cache = BattleCache(self.db, self.game_id, self.BATCH_SIZE)
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        self._run_loop()

    def resume(self, game_id, start_time, moves):
        """Restore an unfinished battle by replaying its stored moves, then continue it."""
        self.game_id = game_id
        self.start_time = start_time
        self.cache = BattleCache(self.db, game_id, self.BATCH_SIZE)
        for move in moves:
            notation = move["notation"]
            error = self._validate(notation)
            if error is not None:
                raise ValueError(f"走法 {notation} 无法重放（{error}）")
            self._perform(notation, replay=True)
        self.cache.last_flushed_move_index = len(self.history)
        self._log("resume", f"从第 {len(self.history)} 手恢复对局")
        if self.history:
            result = self._check_result(self.history[-1])
            if result is not None:
                self._finish(*result)
                return
        self._run_loop()

    def _run_loop(self):
        self._print_state()
        while not self.finished and not self.suspended:
            prompt = f"[{self.players[self.turn].name}({self._side_label(self.turn)})] > "
            text = self._read(prompt)
            if text is None:
                break
            if not text:
                continue
            command = text.lower()
            if command in ("u", "undo", "悔棋"):
                self._undo()
            elif command in ("f", "forfeit", "认输"):
                self._forfeit()
            elif command in ("t", "tip", "提示"):
                self._show_tip()
            elif command in ("h", "help", "帮助"):
                print(self.HELP_TEXT)
            elif command in ("s", "save", "exit", "退出", "保存"):
                self._suspend("save_exit", "对局已保存")
            else:
                self._handle_move(text)
            if not self.finished and not self.suspended:
                self._print_state()

    def _read(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            self._suspend("abnormal_exit", "异常退出，已保存当前对局数据")
            return None

    def _print_state(self):
        print(self.render())
        print(f"第 {len(self.history) + 1} 手 | 当前走子: {self.players[self.turn].name}"
              f"（{self._side_label(self.turn)}）")

    def _side_label(self, side):
        return "先手" if side == 0 else "后手"

    # ----- moves -----
    def _handle_move(self, text):
        try:
            notation = self._parse_move(text)
        except ValueError as exc:
            print(f"输入错误：{exc}")
            return
        error = self._validate(notation)
        if error is not None:
            print(f"走法不合法：{error}")
            return
        record = self._perform(notation)
        self._log("move", f"第 {record['move_index']} 手 {notation}")
        for message in self._warnings(record):
            print(message)
        result = self._check_result(record)
        if result is not None:
            self._finish(*result)

    def _perform(self, notation, replay=False):
        side = self.turn
        undo = self._apply(notation)
        self.turn = 1 - side
        record = {
            "move_index": len(self.history) + 1,
            "side": side,
            "player_id": self.players[side].player_id,
            "color": self.side_color(side),
            "notation": notation,
            "timestamp": time.time(),
            "undo": undo,
        }
        self.history.append(record)
        self.can_undo = True
        if not replay:
            self.cache.add(record)
        return record

    def _undo(self):
        if not self.history:
            print("当前没有可以撤销的步数。")
            return
        if not self.can_undo:
            print("只能撤销最后一步，且不能连续撤销。")
            return
        record = self.history.pop()
        self._revert(record["undo"], record["notation"])
        self.turn = record["side"]
        if not self.cache.discard_last(record["move_index"]):
            self.db.mark_move_undone(self.game_id, record["move_index"])
        self.can_undo = False
        self._log("undo", f"撤销第 {record['move_index']} 手 {record['notation']}")
        print(f"已撤销第 {record['move_index']} 手。")

    def _forfeit(self):
        choice = self._read(
            f"认输方（1={self.player1.name}, 2={self.player2.name}, 其他取消）: "
        )
        if choice is None:
            return
        if choice == "1":
            loser = 0
        elif choice == "2":
            loser = 1
        else:
            print("已取消认输。")
            return
        winner = 1 - loser
        self._finish(
            winner,
            f"{self.players[loser].name} 认输，{self.players[winner].name} 获胜（认输）",
        )

    # ----- persistence -----
    def _finish(self, winner_side, text):
        if self.finished:
            return
        self.finished = True
        self.winner_side = winner_side
        self.result_text = text
        self.end_time = time.time()
        self.cache.flush()
        winner_id = self.players[winner_side].player_id if winner_side is not None else None
        sequence = " ".join(record["notation"] for record in self.history)
        self.db.finish_game(self.game_id, winner_id, self.end_time,
                            len(self.history), sequence)
        self._log("finish", text)
        print(self.render())
        print(f"对局结束：{text}")

    def _suspend(self, operation_type, message):
        if self.finished or self.suspended:
            return
        self.suspended = True
        if self.cache is not None:
            self.cache.flush()
        self._log(operation_type, message)
        print(f"{message}（可在主菜单【继续对局】中恢复）")

    def _log(self, operation_type, detail):
        timestamp = time.time()
        self.operation_logs.append({
            "operation_type": operation_type,
            "timestamp": timestamp,
            "detail": detail,
        })
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, timestamp, detail)
