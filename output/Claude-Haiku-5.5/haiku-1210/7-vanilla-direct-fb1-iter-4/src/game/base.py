"""Shared battle life-cycle: play loop, undo, forfeit, pause and persistence."""
import time

from utils.console import read_line, InputClosed
from utils.display import format_timestamp

HELP_TEXT = ("指令说明: 直接输入走法 落子 | u 悔棋(仅可撤销上一步) | g 认输 | "
             "q 暂存并退出 | h 帮助")
CACHE_INTERVAL = 5


class BaseBattle:
    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.move_stack = []
        self.finished = False
        self.paused = False
        self.winner = None
        self.undo_available = False
        self.operation_log = []

    # ----- hooks implemented by subclasses -----
    def current_player(self):
        raise NotImplementedError

    def side_label(self, player):
        return ""

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def board_text(self, style):
        raise NotImplementedError

    def parse_move(self, text):
        raise NotImplementedError

    def validate_move(self, move):
        raise NotImplementedError

    def execute_move(self, move):
        raise NotImplementedError

    def revert_move(self, move):
        raise NotImplementedError

    def move_token(self, move):
        raise NotImplementedError

    def token_to_move(self, token):
        raise NotImplementedError

    def check_outcome(self):
        """Return None to continue, "draw", or the winning Player."""
        return None

    def after_move_hint(self):
        return []

    def extra_command(self, text):
        return False

    def extra_help(self):
        return ""

    # ----- common behaviour -----
    def move_tokens(self):
        return [self.move_token(move) for move in self.move_stack]

    def log(self, text):
        self.operation_log.append("%s %s" % (format_timestamp(time.time()), text))
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, text)

    def _save_state(self):
        if self.game_id is None or self.finished:
            return
        self.config_manager.save_unfinished_battle({
            "game_id": self.game_id,
            "game_type": self.GAME_TYPE,
            "player1_id": self.player1.player_id,
            "player2_id": self.player2.player_id,
        })

    def _flush(self):
        if self.game_id is None:
            return
        self.db_manager.cache_moves(self.game_id, self.move_tokens())
        self._save_state()

    def start_new(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
            self.start_time)
        self.log("开始对局: %s vs %s" % (self.player1.name, self.player2.name))
        self._save_state()

    def resume(self, game_id, tokens):
        """Restore a paused battle by replaying its recorded moves."""
        record = self.db_manager.get_game(game_id)
        if record is None:
            raise ValueError("对局记录不存在")
        self.game_id = game_id
        self.start_time = record["start_time"]
        for token in tokens:
            move = self.token_to_move(token)
            if move is None or not self.validate_move(move):
                raise ValueError("无效的走法记录: %s" % token)
            self.execute_move(move)
            self.move_stack.append(move)
        self.undo_available = False
        self.paused = False
        self.log("恢复对局, 已恢复 %d 手" % len(tokens))
        self._save_state()

    def print_status(self):
        print(self.board_text(self.config_manager.get_board_style()))

    def run(self):
        """Interactive loop. Returns "finished" or "paused"."""
        if self.game_id is None:
            self.start_new()
        self.paused = False
        print("\n%s对局开始: %s(%s) vs %s(%s)" % (
            self.GAME_TYPE, self.player1.name, self.side_label(self.player1),
            self.player2.name, self.side_label(self.player2)))
        print(HELP_TEXT + self.extra_help())
        self.print_status()
        while not self.finished and not self.paused:
            player = self.current_player()
            print("\n当前回合: %s（%s）" % (player.name, self.side_label(player)))
            try:
                text = read_line("请输入指令> ").strip()
            except InputClosed:
                self.pause()
                raise
            if not text:
                print("输入不能为空，请重新输入。")
                continue
            lowered = text.lower()
            if lowered == "h":
                print(HELP_TEXT + self.extra_help())
                continue
            if lowered == "u":
                self.undo()
                continue
            if lowered == "g":
                self.forfeit(player)
                continue
            if lowered == "q":
                self.pause()
                break
            if self.extra_command(lowered):
                continue
            move = self.parse_move(text)
            if move is None:
                print("坐标格式错误，请重新输入（例如 A10 或 b7e7）。")
                continue
            if not self.validate_move(move):
                print("该落子不合法，请检查位置或规则后重新输入。")
                continue
            self.make_move(move)
        return "finished" if self.finished else "paused"

    def make_move(self, move):
        player = self.current_player()
        self.execute_move(move)
        self.move_stack.append(move)
        self.undo_available = True
        self.log("%s 走子 %s" % (player.name, self.move_token(move)))
        self.print_status()
        for hint in self.after_move_hint():
            print(hint)
        outcome = self.check_outcome()
        if outcome is None:
            if len(self.move_stack) % CACHE_INTERVAL == 0:
                self._flush()
            return
        self._finish(outcome)

    def undo(self):
        if not self.move_stack:
            print("当前没有可以悔的棋。")
            return
        if not self.undo_available:
            print("只能悔棋一步，上一步已经悔过了。")
            return
        move = self.move_stack.pop()
        self.revert_move(move)
        self.undo_available = False
        self.log("悔棋: 撤销 %s" % self.move_token(move))
        self._flush()
        self.print_status()

    def forfeit(self, player):
        winner = self.opponent_of(player)
        self.log("%s 认输" % player.name)
        print("%s 认输，%s 获胜。" % (player.name, winner.name))
        self._finish(winner)

    def pause(self):
        if self.finished or self.paused:
            return
        self._flush()
        self.log("对局暂存退出")
        self.paused = True
        print("对局已暂存，可通过“继续对局”恢复。")

    def _finish(self, outcome):
        if isinstance(outcome, str):
            winner = None
        else:
            winner = outcome
        self.winner = winner
        self.finished = True
        end_time = int(time.time())
        winner_id = winner.player_id if winner is not None else None
        if winner is None:
            self.log("对局结束: 和棋")
        else:
            self.log("对局结束: %s 获胜" % winner.name)
        self.db_manager.finish_game(self.game_id, winner_id, end_time,
                                    len(self.move_stack), self.move_tokens())
        self.config_manager.clear_unfinished_battle()
        if winner is None:
            print("对局结束: 和棋。")
        else:
            print("对局结束: 恭喜 %s 获胜！" % winner.name)
