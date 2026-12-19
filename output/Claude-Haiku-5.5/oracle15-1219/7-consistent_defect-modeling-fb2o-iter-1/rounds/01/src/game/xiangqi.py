"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""
import re

from game import xiangqi_rules as rules
from game.minimax import MinimaxEvaluator
from game.session import BattleSession
from game.xiangqi_rules import COLS, ROWS

INITIAL_LAYOUT = [
    ["r", "h", "e", "a", "k", "a", "e", "h", "r"],
    [None] * 9,
    [None, "c", None, None, None, None, None, "c", None],
    ["p", None, "p", None, "p", None, "p", None, "p"],
    [None] * 9,
    [None] * 9,
    ["P", None, "P", None, "P", None, "P", None, "P"],
    [None, "C", None, None, None, None, None, "C", None],
    [None] * 9,
    ["R", "H", "E", "A", "K", "A", "E", "H", "R"],
]

PIECE_SYMBOLS = {
    "K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}
UNDO_COMMANDS = ("undo", "悔棋")
RESIGN_COMMANDS = ("resign", "forfeit", "认输")
TIP_COMMANDS = ("tip", "提示")
HELP_COMMANDS = ("help", "帮助", "?")
PAUSE_COMMANDS = ("exit", "quit", "pause", "暂停")
_MOVE_PATTERN = re.compile(r"([a-i])([0-9])([a-i])([0-9])")


class XiangqiBoard:
    """10x9 board. grid[row][col] holds piece codes or None."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, row_data in enumerate(INITIAL_LAYOUT):
            self.grid[r] = list(row_data)

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in PIECE_SYMBOLS:
            raise ValueError(f"unknown xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, "  ")
        lines = ["    " + sep.join(chr(ord("a") + c) for c in range(COLS))]
        for r in range(ROWS):
            cells = [PIECE_SYMBOLS[p] if p else "·" for p in self.grid[r]]
            lines.append(f"{r:>2}  " + sep.join(cells))
            if r == 4:
                lines.append("      楚 河" + " " * 14 + "漢 界")
        return "\n".join(lines)


class XiangqiGame:
    """Interactive Xiangqi battle. player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.session = BattleSession("xiangqi", player1, player2, db_manager)
        self.red_to_move = True
        self.last_move = None  # (fr, fc, tr, tc, moved, captured, mover_red)
        self.evaluator = MinimaxEvaluator(tip_window_moves=10)
        self.finished = False
        self.winner = None

    # ----- helpers -------------------------------------------------------
    def _player_for(self, red):
        return self.player1 if red else self.player2

    @staticmethod
    def _coord(row, col):
        return f"{chr(ord('a') + col)}{row}"

    @classmethod
    def _token(cls, fr, fc, tr, tc):
        return cls._coord(fr, fc) + cls._coord(tr, tc)

    @staticmethod
    def _parse_move(text):
        """Parse 'b2e2', 'b2-e2' or 'b2 e2' into (fr, fc, tr, tc); None if invalid."""
        if not isinstance(text, str):
            return None
        cleaned = text.strip().lower().replace(" ", "").replace("-", "")
        match = _MOVE_PATTERN.fullmatch(cleaned)
        if not match:
            return None
        fc = ord(match.group(1)) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (rules.in_bounds(from_row, from_col) and rules.in_bounds(to_row, to_col)):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        if rules.is_red(piece) != self.red_to_move:
            return False
        return rules.is_legal(self.board.grid, from_row, from_col, to_row, to_col)

    def make_move(self, fr, fc, tr, tc):
        """Validate and execute a move. Returns True on success."""
        if self.finished or not self._is_valid_move(fr, fc, tr, tc):
            return False
        grid = self.board.grid
        moved = grid[fr][fc]
        captured = grid[tr][tc]
        mover_red = rules.is_red(moved)
        self.board.place_piece(tr, tc, moved)
        self.board.place_piece(fr, fc, None)
        self.last_move = (fr, fc, tr, tc, moved, captured, mover_red)
        self.session.add_move(self._token(fr, fc, tr, tc))
        self.red_to_move = not mover_red
        return True

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False
        if self.last_move is None:
            print("没有可以悔的棋（只能悔上一步）。")
            return False
        fr, fc, tr, tc, moved, captured, mover_red = self.last_move
        self.board.place_piece(fr, fc, moved)
        self.board.place_piece(tr, tc, captured)
        self.red_to_move = mover_red
        self.session.undo_last_move()
        self.session.log_operation("undo", self._token(fr, fc, tr, tc))
        self.last_move = None
        print("已悔棋，请重新走子。")
        return True

    def resume(self, record):
        """Restore an unfinished battle from a database record and replay its moves."""
        tokens = record.get("move_sequence", "").split() if record.get("move_sequence") else []
        self.session.restore(record["game_id"], record["start_time"], tokens)
        self.board = XiangqiBoard()
        self.red_to_move = True
        self.last_move = None
        for token in tokens:
            parsed = self._parse_move(token)
            if parsed is None:
                raise ValueError(f"无法恢复的走法记录: {token}")
            fr, fc, tr, tc = parsed
            moved = self.board.grid[fr][fc]
            if moved is None:
                raise ValueError(f"走法记录与棋盘不一致: {token}")
            captured = self.board.grid[tr][tc]
            mover_red = rules.is_red(moved)
            self.board.place_piece(tr, tc, moved)
            self.board.place_piece(fr, fc, None)
            self.last_move = (fr, fc, tr, tc, moved, captured, mover_red)
            self.red_to_move = not mover_red
        self.session.log_operation("resume", f"恢复对局，已有 {len(tokens)} 步")
        return self

    def _finish(self, winner_player):
        self.finished = True
        self.winner = winner_player
        self.session.finish(winner_player.player_id if winner_player else None)

    def forfeit(self):
        if self.finished:
            return
        loser_red = self.red_to_move
        winner = self._player_for(not loser_red)
        self.session.log_operation("forfeit", f"{self._player_for(loser_red).name} 认输")
        print(f"{self._player_for(loser_red).name} 认输。")
        self._finish(winner)

    def _after_move(self, mover_red):
        opponent_red = not mover_red
        grid = self.board.grid
        if not rules.has_legal_move(grid, opponent_red):
            if rules.in_check(grid, opponent_red):
                print("将死！")
            else:
                print("困毙（无子可动）！")
            self._finish(self._player_for(mover_red))
            return
        if rules.in_check(grid, opponent_red):
            print("将军！")

    def tip(self):
        result = self.evaluator.get_tip(self.board.grid, self.red_to_move, self.session.moves)
        self.session.log_operation("tip", "requested")
        if result is None or result["move"] is None:
            print("当前无可用提示。")
            return
        fr, fc, tr, tc = result["move"]
        print(f"推荐走法：{self._token(fr, fc, tr, tc)}（评估值 {result['score']:.0f}，"
              f"参考最近 {len(result['window'])} 步）")

    # ----- interaction ---------------------------------------------------
    def _print_help(self):
        print("命令：走法如 b2e2（列 a-i，行 0-9）；undo/悔棋 悔上一步；tip/提示 推荐走法；"
              "resign/认输 认输；exit/暂停 保存并返回。")

    def _announce_result(self):
        if self.finished and self.winner is not None:
            print(f"对局结束，胜者：{self.winner.name}")

    def run(self):
        if not self.session.is_started:
            self.session.start()
        print("===== 中国象棋对局 (Xiangqi) =====")
        print(f"红方: {self.player1.name}    黑方: {self.player2.name}")
        style = self.config_manager.display_style
        try:
            while not self.finished:
                print(self.board.render(style))
                red = self.red_to_move
                player = self._player_for(red)
                side = "红" if red else "黑"
                raw = input(f"[{player.name}({side})] 请输入走法(如 b2e2)或命令"
                            f"(undo/tip/认输/help): ").strip()
                command = raw.lower()
                if command in PAUSE_COMMANDS:
                    print("对局已暂停，进度已保存，可通过「继续对局」恢复。")
                    break
                if command in UNDO_COMMANDS:
                    self.undo()
                    continue
                if command in RESIGN_COMMANDS:
                    self.forfeit()
                    continue
                if command in TIP_COMMANDS:
                    self.tip()
                    continue
                if command in HELP_COMMANDS:
                    self._print_help()
                    continue
                parsed = self._parse_move(raw)
                if parsed is None:
                    print("输入错误：走法格式应为 起点+终点，例如 b2e2。")
                    continue
                if not self._is_valid_move(*parsed):
                    print("走法不合法（棋子规则不允许、会导致己方被将、或王见面）。")
                    continue
                self.make_move(*parsed)
                self._after_move(red)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局进度已保存，可通过「继续对局」恢复。")
        finally:
            if not self.finished:
                self.session.flush()
        self._announce_result()
        return self.winner
