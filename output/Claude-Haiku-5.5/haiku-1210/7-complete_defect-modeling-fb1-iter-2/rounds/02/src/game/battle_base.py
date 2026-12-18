"""Shared battle infrastructure: move cache, persistence, undo and the interactive loop."""

import time

CACHE_SIZE = 5

GENERAL_HELP = (
    "通用指令：\n"
    "  undo / 悔棋    撤销最近一步（仅限本次运行中下出的最后一步）\n"
    "  forfeit / 认输  当前行棋方认输\n"
    "  save / 退出    保存对局并返回主菜单（之后可通过“继续对局”恢复）\n"
    "  help / 帮助    显示帮助"
)


class BattleBase:
    game_type = ""
    SIDES = ()

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []          # every move record in order, including undone ones
        self._pending = []       # records not yet written to the database
        self.current_side = self.SIDES[0]
        self.undo_available = False
        self.finished = False
        self.stop_requested = False
        self.result_message = ""

    # ----- side helpers -----
    def player_of_side(self, side):
        return self.player1 if side == self.SIDES[0] else self.player2

    def other_side(self, side):
        return self.SIDES[1] if side == self.SIDES[0] else self.SIDES[0]

    def side_label(self, side):
        return side

    # ----- hooks for subclasses -----
    def render(self):
        raise NotImplementedError

    def handle_move(self, text):
        raise NotImplementedError

    def _replay(self, coordinate, side):
        raise NotImplementedError

    def _revert_board(self, record):
        raise NotImplementedError

    def help_text(self):
        return GENERAL_HELP

    # ----- move bookkeeping -----
    def active_moves(self):
        return [m for m in self.moves if not m["is_undone"]]

    def sequence_text(self):
        return " ".join(m["coordinate"] for m in self.active_moves())

    def record_move(self, coordinate, side):
        record = {
            "db_id": None,
            "move_number": len(self.active_moves()) + 1,
            "coordinate": coordinate,
            "side": side,
            "timestamp": time.time(),
            "is_undone": False,
            "undo_info": None,
        }
        self.moves.append(record)
        self._pending.append(record)
        if len(self._pending) >= CACHE_SIZE:
            self.flush()
        return record

    def _mark_undone(self):
        active = self.active_moves()
        if not active:
            return None
        record = active[-1]
        record["is_undone"] = True
        if record["db_id"] is not None:
            # Records not yet written are already pending and will be written undone.
            self._pending.append(record)
        return record

    def flush(self):
        if self.game_id is None or not self._pending:
            return
        ids = self.db.write_moves(self.game_id, self._pending)
        for record, db_id in zip(self._pending, ids):
            record["db_id"] = db_id
        self._pending = []

    def log_operation(self, operation_type, details=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, time.time(), details)

    # ----- lifecycle -----
    def _start_record(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
        self.log_operation("start", "%s vs %s" % (self.player1.name, self.player2.name))

    def resume(self, game_id):
        """Recover an unfinished battle by replaying its persisted active moves."""
        battle = self.db.get_battle(game_id)
        if battle is None:
            return False
        rows = self.db.get_active_moves(game_id)
        self.game_id = game_id
        self.start_time = battle["start_time"]
        self.current_side = self.SIDES[0]
        for row in rows:
            if not self._replay(row["coordinate"], row["side"]):
                return False
        self.moves = [{
            "db_id": row["move_id"],
            "move_number": index + 1,
            "coordinate": row["coordinate"],
            "side": row["side"],
            "timestamp": row["timestamp"],
            "is_undone": False,
            "undo_info": None,
        } for index, row in enumerate(rows)]
        self._pending = []
        self.undo_available = False
        self.db.update_battle_progress(game_id, "in_progress", len(rows))
        self.log_operation("resume", "恢复对局，已加载 %d 步" % len(rows))
        return True

    def handle_command(self, text):
        low = text.strip().lower()
        if low in ("help", "帮助", "h", "?"):
            print(self.help_text())
            return
        if low in ("undo", "悔棋"):
            self._undo()
            return
        if low in ("forfeit", "resign", "认输"):
            loser = self.player_of_side(self.current_side)
            winner = self.player_of_side(self.other_side(self.current_side))
            self.finish(winner, "%s 认输" % loser.name)
            return
        if low in ("save", "exit", "quit", "退出", "保存"):
            self.stop_requested = True
            return
        self.handle_move(text)

    def _undo(self):
        active = self.active_moves()
        if not active or not self.undo_available or active[-1]["undo_info"] is None:
            print("无法悔棋：只能撤销最近一步，且仅限本次运行中下出的棋步。")
            return
        record = self._mark_undone()
        self._revert_board(record)
        self.undo_available = False
        self.log_operation("undo", "撤销 %s" % record["coordinate"])
        print("已悔棋：撤销 %s" % record["coordinate"])

    def finish(self, winner, reason):
        self.flush()
        end_time = time.time()
        winner_id = winner.player_id if winner is not None else None
        self.db.finish_game(self.game_id, winner_id, end_time,
                            len(self.active_moves()), self.sequence_text())
        self.log_operation("finish", reason)
        self.finished = True
        if winner is not None:
            self.result_message = "对局结束：%s 获胜（%s）" % (winner.name, reason)
        else:
            self.result_message = "对局结束：平局（%s）" % reason
        if self.config.get_unfinished_battle_id() == self.game_id:
            self.config.set_unfinished_battle_id(None)

    def suspend(self):
        """Persist the battle as unfinished so it can be continued later."""
        if self.game_id is None or self.finished:
            return
        self.flush()
        self.db.update_battle_progress(self.game_id, "unfinished", len(self.active_moves()))
        self.log_operation("suspend", "保存未完成对局")
        self.config.set_unfinished_battle_id(self.game_id)
        self.config.set_last_exit_time()

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.finished:
            return "finished"
        if self.game_id is None:
            self._start_record()
        try:
            while not self.finished and not self.stop_requested:
                print(self.render())
                side = self.current_side
                print("当前回合：%s（%s）" % (self.player_of_side(side).name, self.side_label(side)))
                text = input("请输入走子指令（输入 help 查看帮助）> ").strip()
                if text:
                    self.handle_command(text)
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常退出，正在保存对局数据...")
            self.stop_requested = True

        if self.finished:
            print(self.render())
            print(self.result_message)
            return "finished"
        self.suspend()
        print("对局已保存为未完成状态，可通过“继续对局”恢复。")
        return "suspended"
