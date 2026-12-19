"""Entry point: command line board game battle and data statistics system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime  # noqa: E402

from data.analytics import AnalyticsCenter, EXPORT_DATASETS  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.player import Player, PlayerManager  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import DISPLAY_STYLES, ConfigManager  # noqa: E402

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}

MAIN_MENU = """
==================== 棋类对战与数据统计系统 ====================
  1. 开始新对局
  2. 继续对局
  3. 查看历史数据
  4. 数据分析中心
  5. 退出系统
  [S] 系统配置
================================================================"""


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class BoardGameApp:
    def __init__(self):
        self.config = ConfigManager()
        self.db = DatabaseManager(self.config.db_path)
        self.players = PlayerManager(self.db, self.config.max_stored_players)
        self.analytics = AnalyticsCenter(self.db)

    # ----- startup / main loop --------------------------------------------

    def run(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print("检测到 %d 场未完成对局（可能因异常退出），可通过“继续对局”恢复。" % len(unfinished))
        try:
            while True:
                print(MAIN_MENU)
                choice = input("请输入功能编号: ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice.upper() == "S":
                    self.system_config()
                elif choice == "5":
                    print("已退出系统，未完成的对局已保留，可在下次启动时继续。")
                    break
                else:
                    print("输入无效，请输入 1-5 之间的数字（或 S 进入系统配置）。")
        except (EOFError, KeyboardInterrupt):
            print("\n系统已退出，未完成的对局已保留。")
        finally:
            self.db.close()

    # ----- helpers --------------------------------------------------------

    def _pick_player(self, prompt, exclude=None):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家，请先在系统配置中创建玩家。")
            return None
        for player in players:
            print("  [%d] %s" % (player.player_id, player.name))
        raw = input(prompt).strip()
        if not raw.isdigit():
            print("输入无效，请输入玩家编号。")
            return None
        selected = next((p for p in players if p.player_id == int(raw)), None)
        if selected is None:
            print("未找到该编号的玩家。")
            return None
        if exclude is not None and selected.player_id == exclude.player_id:
            print("两名玩家不能相同。")
            return None
        return selected

    def _build_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    # ----- lobby functions ------------------------------------------------

    def start_new_battle(self):
        print("请选择棋种: [1] 五子棋  [2] 中国象棋  [0] 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效，请输入 0-2 之间的数字。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._pick_player("请选择第一位玩家编号（五子棋为黑方，象棋为红方）: ")
        if player1 is None:
            return
        player2 = self._pick_player("请选择第二位玩家编号: ", exclude=player1)
        if player2 is None:
            return
        game = self._build_game(game_type, player1, player2)
        game.start()

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有可继续的未完成对局。")
            return
        for index, row in enumerate(unfinished, 1):
            print("[%d] 对局%d %s: %s vs %s 已走 %d 手 开始于 %s" % (
                index, row["game_id"], GAME_NAMES.get(row["game_type"], row["game_type"]),
                row["player1_name"], row["player2_name"], row["total_moves"],
                format_time(row["start_time"])))
        raw = input("请选择要继续的对局编号（0 返回）: ").strip()
        if not raw.isdigit() or not (0 <= int(raw) <= len(unfinished)):
            print("输入无效。")
            return
        if int(raw) == 0:
            return
        row = unfinished[int(raw) - 1]
        player1 = self._load_player(row["player1_id"], row["player1_name"])
        player2 = self._load_player(row["player2_id"], row["player2_name"])
        game = self._build_game(row["game_type"], player1, player2)
        tokens = (row["move_sequence"] or "").split()
        if not game.load_moves(tokens):
            print("对局数据损坏，无法恢复该对局。")
            self.db.abandon_game(row["game_id"])
            return
        game.start(resume_game_id=row["game_id"])

    def _load_player(self, player_id, fallback_name):
        player = self.players.get_player(player_id)
        if player is None:
            return Player(player_id, fallback_name or "未知玩家")
        return player

    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print("%-6s %-8s %-22s %-19s %-19s %-6s %-12s %-12s" % (
            "编号", "棋种", "对局双方", "开始时间", "结束时间", "步数", "结果", "状态"))
        for row in rows:
            if row["winner_name"]:
                result = "%s胜" % row["winner_name"]
            elif row["status"] == "finished":
                result = "平局"
            else:
                result = "-"
            print("%-6d %-8s %-22s %-19s %-19s %-6d %-12s %-12s" % (
                row["game_id"], GAME_NAMES.get(row["game_type"], row["game_type"]),
                "%s vs %s" % (row["player1_name"], row["player2_name"]),
                format_time(row["start_time"]), format_time(row["end_time"]),
                row["total_moves"], result, row["status"]))
            if row["key_move_sequence"]:
                print("       关键走法: %s" % row["key_move_sequence"])

    # ----- data analysis center ------------------------------------------

    def analysis_center(self):
        while True:
            print("\n==================== 数据分析中心 ====================")
            print("  1. 7日对战频率排名")
            print("  2. 胜率统计")
            print("  3. 高频开局序列与开局热力图")
            print("  4. 导出分析结果为 CSV")
            print("  0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_patterns()
            elif choice == "4":
                self._export()
            else:
                print("输入无效，请输入 0-4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(self.analytics.window_days)
        print("\n最近 %d 日对战频率排名:" % self.analytics.window_days)
        if not ranking:
            print("  窗口期内暂无对战记录。")
        for index, (name, count) in enumerate(ranking, 1):
            print("  第%d名  %s  %d 场" % (index, name, count))

    def _show_win_rate(self):
        player = self._pick_player("请选择玩家编号: ")
        if player is None:
            return
        print("棋种: [0] 全部  [1] 五子棋  [2] 中国象棋")
        choice = input("请输入编号: ").strip()
        game_type = {"0": None, "1": "gomoku", "2": "xiangqi"}.get(choice, "invalid")
        if game_type == "invalid":
            print("输入无效。")
            return
        total_rate = self.analytics.get_win_rate(player.player_id, game_type)
        print("\n%s 总体胜率: %.2f%%" % (player.name, total_rate * 100))
        print("周胜率:")
        for label, rate, total in self.analytics.get_win_rate_by_period(
                player.player_id, "weekly", game_type):
            print("  %s  %.2f%%  (%d 场)" % (label, rate * 100, total))
        print("月胜率:")
        for label, rate, total in self.analytics.get_win_rate_by_period(
                player.player_id, "monthly", game_type):
            print("  %s  %.2f%%  (%d 场)" % (label, rate * 100, total))
        print("按对手等级:")
        for level, (rate, total) in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            print("  %s对手  %.2f%%  (%d 场)" % (level, rate * 100, total))

    def _show_patterns(self):
        patterns = self.analytics.get_top_sequences()
        print("\n高频开局移动序列（连续子序列挖掘）:")
        if not patterns:
            print("  暂无满足支持度阈值的序列。")
        for sequence, support in patterns:
            print("  %s  (支持度 %d)" % (sequence, support))
        heatmap = self.analytics.build_opening_heatmap("gomoku")
        print("\n五子棋开局热力图:")
        print(heatmap.ascii_output)

    def _export(self):
        print("导出数据集: [1] 7日对战排名  [2] 胜率统计  [3] 高频开局序列")
        choice = input("请输入编号: ").strip()
        mapping = {"1": "ranking", "2": "win_rate", "3": "sequences"}
        if choice not in mapping or mapping[choice] not in EXPORT_DATASETS:
            print("输入无效。")
            return
        dataset = mapping[choice]
        default_path = os.path.join("exports", "analysis_%s.csv" % dataset)
        path = input("请输入导出文件路径（默认 %s）: " % default_path).strip() or default_path
        try:
            report = self.analytics.export_csv(path, dataset)
        except (OSError, ValueError) as exc:
            print("导出失败: %s" % exc)
            return
        print("导出成功: %s (%s) 生成时间 %s" % (
            report["file_path"], report["format"], format_time(report["generated_at"])))

    # ----- system configuration -------------------------------------------

    def system_config(self):
        while True:
            print("\n==================== 系统配置 ====================")
            print("  1. 棋盘显示样式（当前: %s）" % self.config.get_display_style())
            print("  2. 玩家管理")
            print("  3. 清空全部数据")
            print("  0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._set_display_style()
            elif choice == "2":
                self._manage_players()
            elif choice == "3":
                self._clear_all()
            else:
                print("输入无效，请输入 0-3 之间的数字。")

    def _set_display_style(self):
        print("显示样式: [1] compact 紧凑  [2] standard 标准  [3] expanded 扩展")
        choice = input("请输入编号: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        style = mapping.get(choice)
        if style is None or style not in DISPLAY_STYLES:
            print("输入无效。")
            return
        self.config.set_display_style(style)
        print("棋盘显示样式已切换为 %s。" % style)

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n当前玩家 (%d/%d):" % (len(players), self.players.max_players))
            for player in players:
                print("  [%d] %s" % (player.player_id, player.name))
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、重复、过长或已达到玩家数量上限。")
                else:
                    print("玩家 %s 创建成功，编号 %d。" % (player.name, player.player_id))
            elif choice == "2":
                raw = input("请输入要删除的玩家编号: ").strip()
                if raw.isdigit() and self.players.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：未找到该玩家。")
            else:
                print("输入无效。")

    def _clear_all(self):
        confirm = input("该操作将清空所有玩家与对局数据，请输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self.players.max_players = self.config.max_stored_players
        print("系统数据已清空，配置已恢复为默认状态。")


def main():
    app = BoardGameApp()
    app.run()


if __name__ == "__main__":
    main()
