"""Command line application: main lobby, battle launching, analysis and system configuration."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager, default_data_dir

GAME_OPTIONS = {"1": "gomoku", "2": "xiangqi"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋 Gomoku", "xiangqi": "中国象棋 Chinese Chess"}
STYLE_OPTIONS = {"1": "compact", "2": "standard", "3": "expanded"}
ROSTER_LIMIT = 10
INVALID_INPUT = "无效输入，请输入菜单中列出的数字编号。"
MAIN_MENU_ITEMS = (
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
)


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class GameApp:
    """Owns the database connection and drives every menu of the program."""

    def __init__(self, db_path=None, config_path=None, input_func=input, output_func=print):
        self.input_func = input_func
        self.output_func = output_func
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or os.path.join(default_data_dir(), "battle_records.db"))
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------ io helpers
    def _print(self, text=""):
        self.output_func(text)

    def _ask(self, prompt):
        return self.input_func(prompt).strip()

    def _error(self, text):
        self._print(f"[错误] {text}")

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    # ------------------------------------------------------------ lifecycle
    def run(self):
        try:
            self._main_loop()
        except (EOFError, KeyboardInterrupt):
            self._print("\n检测到输入中断，正在保存状态并退出...")
            self._save_exit_state()
        finally:
            self.shutdown()

    def shutdown(self):
        self.db.close()

    def _main_loop(self):
        while True:
            self._show_main_menu()
            choice = self._ask("请选择功能编号: ")
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self.exit_system()
                return
            elif choice.lower() == "c":
                self.system_config()
            else:
                self._error(INVALID_INPUT)

    def _show_main_menu(self):
        self._print("")
        self._print("========== 棋类对战与数据统计系统 ==========")
        for index, item in enumerate(MAIN_MENU_ITEMS, start=1):
            self._print(f"{index}. {item}")
        self._print("(输入 c 进入系统配置 System Configuration)")
        unfinished = len(self.db.list_unfinished_games())
        if unfinished:
            self._print(f"提示: 检测到 {unfinished} 场未完成对局，可通过 Continue Battle 恢复。")

    def _save_exit_state(self):
        try:
            count = len(self.db.list_unfinished_games())
            self.config.set("last_exit_unfinished_battles", count)
            self.config.set("last_exit_time", time.time())
        except Exception:  # state persistence must never block exit
            pass

    def exit_system(self):
        self._save_exit_state()
        count = len(self.db.list_unfinished_games())
        if count:
            self._print(f"已保存 {count} 场未完成对局，下次可通过 Continue Battle 继续。")
        self._print("感谢使用，再见！")

    # ------------------------------------------------------------ battles
    def _make_game(self, game_type, player1, player2):
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.input_func = self.input_func
        game.output_func = self.output_func
        return game

    def _report_result(self, game):
        if game.finished:
            if game.winner is not None:
                self._print(f"对局结束，胜者: {game.winner.name}")
            else:
                self._print("对局结束，无胜者。")
        elif game.suspended:
            self._print("对局已保存，可通过 Continue Battle 继续。")

    def start_new_battle(self):
        self._print("请选择游戏类型:")
        self._print("1. 五子棋 Gomoku")
        self._print("2. 中国象棋 Chinese Chess")
        self._print("0. 返回")
        choice = self._ask("请输入编号: ")
        if choice == "0":
            return
        if choice not in GAME_OPTIONS:
            self._error(INVALID_INPUT)
            return
        game_type = GAME_OPTIONS[choice]
        player1 = self._choose_player("玩家1（先手）")
        if player1 is None:
            return
        player2 = self._choose_player("玩家2（后手）", exclude=player1)
        if player2 is None:
            return
        game = self._make_game(game_type, player1, player2)
        game.start_new()
        self._report_result(game)

    def _show_roster(self):
        roster = self.players.list_roster(ROSTER_LIMIT)
        if not roster:
            self._print("暂无玩家档案，请输入新名称创建。")
            return
        self._print(f"玩家档案（最多显示 {ROSTER_LIMIT} 个）:")
        for player in roster:
            self._print(f"  ID {player.player_id}: {player.name}")

    def _choose_player(self, title, exclude=None):
        while True:
            self._show_roster()
            text = self._ask(f"选择{title}：输入玩家ID，或输入新玩家名称（0 返回）: ")
            if text == "0":
                return None
            if not text:
                self._error("输入不能为空。")
                continue
            if text.isdigit():
                player = self.players.get_player(int(text))
            else:
                player = self.players.get_player_by_name(text) or self.players.create_player(text)
            if player is None:
                self._error("未找到该玩家，或玩家名称不合法/已被占用。")
                continue
            if exclude is not None and player == exclude:
                self._error("同一玩家不能与自己对战。")
                continue
            return player

    def continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            self._print("没有可以继续的未完成对局。")
            return
        names = self._names()
        self._print("未完成对局列表:")
        for row in rows:
            self._print(
                f"  [{row['game_id']}] {GAME_NAMES.get(row['game_type'], row['game_type'])}  "
                f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')}  "
                f"已走 {row['total_moves']} 步  开始于 {_fmt_time(row['start_time'])}"
            )
        text = self._ask("输入要继续的对局编号（0 返回）: ")
        if text == "0":
            return
        match = next((r for r in rows if str(r["game_id"]) == text), None)
        if match is None:
            self._error("未找到该未完成对局。")
            return
        player1 = self.players.get_player(match["player1_id"])
        player2 = self.players.get_player(match["player2_id"])
        if player1 is None or player2 is None:
            self._error("对局中的玩家档案已被删除，无法恢复对局。")
            return
        game = self._make_game(match["game_type"], player1, player2)
        game.resume(match["game_id"], match["move_sequence"] or "")
        self._report_result(game)

    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            self._print("暂无历史对局记录。")
            return
        names = self._names()
        self._print("历史对局列表:")
        for row in rows:
            winner = names.get(row["winner_id"], "?") if row["winner_id"] is not None else "-"
            self._print(
                f"[{row['game_id']}] {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')} | "
                f"开始 {_fmt_time(row['start_time'])} | 结束 {_fmt_time(row['end_time'])} | "
                f"步数 {row['total_moves']} | 胜者 {winner} | 状态 {row['status']}"
            )
            if row["move_sequence"]:
                self._print(f"    关键走法: {row['move_sequence'][:80]}")

    # ------------------------------------------------------------ analysis
    def analysis_center(self):
        while True:
            self._print("")
            self._print("---------- 数据分析中心 Data Analysis Center ----------")
            self._print("1. 近7天对战频次排行 (activity ranking)")
            self._print("2. 胜率统计 (win rate)")
            self._print("3. 分周期胜率 (weekly/monthly win rate)")
            self._print("4. 开局热力图 (opening heatmap)")
            self._print("5. 高频走法序列 (sequence patterns)")
            self._print("6. 导出 CSV (export)")
            self._print("0. 返回")
            choice = self._ask("请选择功能编号: ")
            if choice == "0":
                return
            handlers = {
                "1": self._activity_ranking,
                "2": self._win_rate,
                "3": self._win_rate_period,
                "4": self._heatmap,
                "5": self._sequence_patterns,
                "6": self._export,
            }
            if choice in handlers:
                handlers[choice]()
            else:
                self._error(INVALID_INPUT)

    def _choose_game_type(self, allow_all=False):
        self._print("游戏类型: 1. 五子棋  2. 中国象棋" + ("  3. 全部" if allow_all else ""))
        choice = self._ask("请选择: ")
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        if allow_all and choice == "3":
            return None
        self._error(INVALID_INPUT)
        return "invalid"

    def _ask_player_id(self):
        text = self._ask("请输入玩家ID: ")
        if not text.isdigit() or self.players.get_player(int(text)) is None:
            self._error("玩家ID不存在。")
            return None
        return int(text)

    def _activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        if not ranking:
            self._print("近7天没有对局记录。")
            return
        self._print("近7天对战频次排行:")
        for rank, (name, count) in enumerate(ranking, start=1):
            self._print(f"  {rank:>2}. {name}  ({count} 场)")

    def _win_rate(self):
        pid = self._ask_player_id()
        if pid is None:
            return
        game_type = self._choose_game_type(allow_all=True)
        if game_type == "invalid":
            return
        rate = self.analytics.get_win_rate(pid, game_type)
        self._print(f"胜率: {rate * 100:.2f}%")
        levels = self.analytics.get_win_rate_by_opponent_level(pid, game_type)
        self._print("按对手水平的胜率:")
        for level, value in levels.items():
            self._print(f"  {level}: {value * 100:.2f}%")

    def _win_rate_period(self):
        pid = self._ask_player_id()
        if pid is None:
            return
        self._print("统计周期: 1. 每周  2. 每月")
        choice = self._ask("请选择: ")
        if choice not in ("1", "2"):
            self._error(INVALID_INPUT)
            return
        period = "weekly" if choice == "1" else "monthly"
        game_type = self._choose_game_type(allow_all=True)
        if game_type == "invalid":
            return
        result = self.analytics.get_win_rate_by_period(pid, period, game_type)
        if not result:
            self._print("没有已完成的对局记录。")
            return
        for label, value in result.items():
            self._print(f"  {label}: {value * 100:.2f}%")

    def _heatmap(self):
        game_type = self._choose_game_type()
        if game_type in (None, "invalid"):
            return
        self._print(self.analytics.build_opening_heatmap(game_type))

    def _sequence_patterns(self):
        game_type = self._choose_game_type()
        if game_type in (None, "invalid"):
            return
        length_text = self._ask("序列长度 (2 或 3，默认 2): ") or "2"
        if length_text not in ("2", "3"):
            self._error(INVALID_INPUT)
            return
        patterns = self.analytics.frequent_sequences(game_type, length=int(length_text), min_support=2)
        if not patterns:
            self._print("没有达到最小支持度的高频走法序列。")
            return
        self._print("高频走法序列（支持度 = 包含该序列的对局数）:")
        for pattern, support in patterns:
            self._print(f"  {' -> '.join(pattern)}  支持度 {support}")

    def _export(self):
        self._print("导出内容: 1. 近7天排行  2. 胜率统计  3. 开局热力图")
        choice = self._ask("请选择: ")
        export_dir = os.path.join(default_data_dir(), "exports")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if choice == "1":
            default_path = os.path.join(export_dir, f"ranking_{stamp}.csv")
            action = lambda path: self.analytics.export_ranking_csv(path, days=7)  # noqa: E731
        elif choice == "2":
            pid = self._ask_player_id()
            if pid is None:
                return
            default_path = os.path.join(export_dir, f"winrate_{pid}_{stamp}.csv")
            action = lambda path: self.analytics.export_win_rate_csv(path, pid)  # noqa: E731
        elif choice == "3":
            game_type = self._choose_game_type()
            if game_type in (None, "invalid"):
                return
            default_path = os.path.join(export_dir, f"heatmap_{game_type}_{stamp}.csv")
            action = lambda path: self.analytics.export_heatmap_csv(path, game_type)  # noqa: E731
        else:
            self._error(INVALID_INPUT)
            return
        path = self._ask(f"输出路径（留空使用 {default_path}）: ") or default_path
        try:
            written = action(path)
        except OSError as exc:
            self._error(f"导出失败: {exc}")
            return
        self._print(f"已导出到: {written}")

    # ------------------------------------------------------------ system configuration
    def system_config(self):
        while True:
            self._print("")
            self._print("---------- 系统配置 System Configuration ----------")
            self._print("1. 玩家管理（创建/删除/查看）")
            self._print(f"2. 棋盘显示样式（当前: {self.config.board_style}）")
            self._print("3. 清空所有数据")
            self._print("0. 返回")
            choice = self._ask("请选择功能编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._player_management()
            elif choice == "2":
                self._board_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                self._error(INVALID_INPUT)

    def _player_management(self):
        while True:
            self._print("1. 创建玩家  2. 删除玩家  3. 查看玩家  0. 返回")
            choice = self._ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                name = self._ask("新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    self._error("名称为空、过长或已存在。")
                else:
                    self._print(f"已创建玩家 {player.name}，ID 为 {player.player_id}")
            elif choice == "2":
                text = self._ask("要删除的玩家ID: ")
                if not text.isdigit():
                    self._error("请输入数字ID。")
                elif self.players.delete_player(int(text)):
                    self._print("玩家已删除。")
                else:
                    self._error("玩家不存在。")
            elif choice == "3":
                self._show_roster()
            else:
                self._error(INVALID_INPUT)

    def _board_style(self):
        self._print("棋盘样式: 1. compact 紧凑  2. standard 标准  3. expanded 扩展")
        choice = self._ask("请选择: ")
        style = STYLE_OPTIONS.get(choice)
        if style is None or style not in BOARD_STYLES:
            self._error(INVALID_INPUT)
            return
        self.config.set_board_style(style)
        self._print(f"棋盘样式已切换为 {style}。")

    def _clear_all_data(self):
        answer = self._ask("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if answer != "YES":
            self._print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self._print("所有数据已清空，系统已恢复默认状态。")
