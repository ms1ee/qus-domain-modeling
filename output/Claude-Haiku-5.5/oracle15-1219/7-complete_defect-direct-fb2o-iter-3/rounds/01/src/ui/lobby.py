"""Command line lobby: main menu, battle management, history, analysis and configuration."""
import datetime
import os

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, VALID_BOARD_STYLES

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_EXPORT_PATH = os.path.join(PROJECT_ROOT, "data", "analysis_export.csv")


def format_time(timestamp):
    if not timestamp:
        return "-"
    return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Main menu controller."""

    def __init__(self, db_manager, config_manager=None, player_manager=None, analytics=None):
        self.db_manager = db_manager
        self.config_manager = config_manager or ConfigManager()
        self.player_manager = player_manager or PlayerManager(db_manager)
        self.analytics = analytics or AnalyticsCenter(db_manager)

    # ----- main menu -----------------------------------------------------
    def run(self):
        self._print_startup_notice()
        while True:
            self._print_main_menu()
            choice = input("请选择功能 (1-5，输入 c 进入系统配置): ").strip().lower()
            if choice == "c":
                self.system_configuration()
            elif choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                print("感谢使用，再见！")
                break
            else:
                print("输入无效，请输入 1-5 之间的数字。")

    def _print_startup_notice(self):
        unfinished = self.db_manager.get_unfinished_games()
        if unfinished:
            print("检测到 %d 场未完成的对局，可通过『继续对局』恢复。" % len(unfinished))

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")
        print("============================================")

    # ----- player helpers ------------------------------------------------
    def _list_players_text(self):
        players = self.player_manager.list_players()
        if not players:
            print("  (暂无玩家，输入新名称即可自动创建)")
        for player in players:
            print("  编号 %d: %s" % (player.player_id, player.name))

    def _select_player(self, prompt):
        """Select an existing player by ID or name, or create one by a new name. None = cancel."""
        print("当前玩家列表：")
        self._list_players_text()
        while True:
            text = input(prompt).strip()
            if text == "0":
                return None
            if not text:
                print("输入不能为空。")
                continue
            if text.isdigit():
                player = self.player_manager.get_player(int(text))
                if player:
                    return player
                print("未找到编号为 %s 的玩家。" % text)
                continue
            player = self.player_manager.get_player_by_name(text)
            if player:
                return player
            player = self.player_manager.create_player(text)
            if player:
                print("已创建新玩家 %s (编号 %d)" % (player.name, player.player_id))
                return player
            print("玩家名称无效（长度 1-20 个字符）。")

    def _find_existing_player(self, prompt):
        text = input(prompt).strip()
        if not text:
            print("输入不能为空。")
            return None
        player = (self.player_manager.get_player(int(text)) if text.isdigit()
                  else self.player_manager.get_player_by_name(text))
        if player is None:
            print("未找到该玩家。")
        return player

    # ----- 1. start new battle --------------------------------------------
    def start_new_battle(self):
        print("\n请选择游戏类型：1. 五子棋  2. 中国象棋  0. 返回")
        while True:
            choice = input("请选择 (0-2): ").strip()
            if choice == "0":
                return
            if choice in ("1", "2"):
                game_type = "gomoku" if choice == "1" else "xiangqi"
                break
            print("输入无效，请输入 0-2 之间的数字。")

        player1 = self._select_player("请输入玩家一(先手/黑/红)的编号或名称，0 返回: ")
        if player1 is None:
            return
        while True:
            player2 = self._select_player("请输入玩家二的编号或名称，0 返回: ")
            if player2 is None:
                return
            if player2.player_id == player1.player_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            break

        game = GAME_CLASSES[game_type](player1, player2, self.db_manager, self.config_manager)
        game.run()

    # ----- 2. continue battle ---------------------------------------------
    def continue_battle(self):
        games = self.db_manager.get_unfinished_games()
        if not games:
            print("没有未完成的对局。")
            return
        print("未完成的对局：")
        for game in games:
            print("  [%d] %s | %s vs %s | 已走 %d 步 | 开始于 %s" % (
                game["game_id"], GAME_TYPE_NAMES.get(game["game_type"], game["game_type"]),
                game["player1_name"], game["player2_name"], game["total_moves"],
                format_time(game["start_time"])))
        text = input("请输入要继续的对局编号(0 返回): ").strip()
        if not text.isdigit() or int(text) == 0:
            return
        record = next((g for g in games if g["game_id"] == int(text)), None)
        if record is None:
            print("未找到该未完成对局。")
            return
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game_class = GAME_CLASSES[record["game_type"]]
        game = game_class(player1, player2, self.db_manager, self.config_manager)
        game.start_time = record["start_time"]
        resume_moves = game_class.parse_sequence(record["move_sequence"])
        game.run(game_id=record["game_id"], resume_moves=resume_moves)

    # ----- 3. history ------------------------------------------------------
    def view_history(self):
        games = self.db_manager.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n========== 历史对局 ==========")
        for game in games:
            moves = " ".join(game["move_sequence"].split()[:10]) or "-"
            print("[%d] %s | 玩家一 %s vs 玩家二 %s" % (
                game["game_id"], GAME_TYPE_NAMES.get(game["game_type"], game["game_type"]),
                game["player1_name"], game["player2_name"]))
            print("     开始: %s  结束: %s" % (
                format_time(game["start_time"]), format_time(game["end_time"])))
            print("     步数: %d  胜者: %s  状态: %s  原因: %s" % (
                game["total_moves"], game["winner_name"] or "-",
                STATUS_NAMES.get(game["status"], game["status"]), game["end_reason"] or "-"))
            print("     关键走法序列(前10步): %s" % moves)
        print("==============================")

    # ----- 4. analysis center ----------------------------------------------
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 近期对战频率排行 (滑动窗口)")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = input("请选择 (0-4): ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入无效，请输入 0-4 之间的数字。")

    def _show_ranking(self):
        text = input("统计天数(默认 7): ").strip()
        days = 7 if not text else (int(text) if text.isdigit() else 0)
        if days <= 0:
            print("统计天数必须为正整数。")
            return
        ranking = self.analytics.get_activity_ranking(days)
        print("\n最近 %d 天对战频率排行：" % days)
        if not ranking:
            print("  (暂无数据)")
        for index, (name, count) in enumerate(ranking, start=1):
            print("  %d. %s  %d 场" % (index, name, count))

    def _show_win_rate(self):
        player = self._find_existing_player("请输入玩家编号或名称: ")
        if player is None:
            return
        pid = player.player_id
        print("\n%s 的胜率统计：" % player.name)
        print("  总体胜率: %.1f%%" % (self.analytics.get_win_rate(pid) * 100))
        for game_type, label in GAME_TYPE_NAMES.items():
            print("  %s 胜率: %.1f%%" % (label, self.analytics.get_win_rate(pid, game_type) * 100))
        for period, label in (("weekly", "周"), ("monthly", "月")):
            print("  按%s统计:" % label)
            rates = self.analytics.get_win_rate_by_period(pid, period)
            if not rates:
                print("    (暂无数据)")
            for key, rate in rates.items():
                print("    %s: %.1f%%" % (key, rate * 100))
        levels = self.analytics.get_win_rate_by_opponent_level(pid)
        level_names = {"strong": "强者", "medium": "中等", "weak": "弱者"}
        print("  按对手水平统计:")
        for level in ("strong", "medium", "weak"):
            print("    对阵%s: %.1f%%" % (level_names[level], levels[level] * 100))

    def _show_heatmap(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋")
        choice = input("请选择 (1-2): ").strip()
        if choice not in ("1", "2"):
            print("输入无效。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        result = self.analytics.get_opening_heatmap(game_type)
        print("\n%s 开局分析（已分析 %d 局）" % (
            GAME_TYPE_NAMES[game_type], result["games_analyzed"]))
        print(result["ascii_heatmap"])
        print("高频走法序列：")
        if not result["frequent_sequences"]:
            print("  (暂无满足支持度的序列)")
        for pattern, support in result["frequent_sequences"]:
            print("  %s  (支持度 %d)" % (" -> ".join(pattern), support))

    def _export_csv(self):
        text = input("导出路径(默认 %s): " % DEFAULT_EXPORT_PATH).strip()
        path = text or DEFAULT_EXPORT_PATH
        try:
            rows = self.analytics.export_analysis_csv(path)
        except OSError as error:
            print("导出失败: %s" % error)
            return
        print("已导出 %d 条分析记录到 %s" % (rows, path))

    # ----- 5. system configuration ------------------------------------------
    def system_configuration(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 玩家管理")
            print("2. 棋盘显示样式切换")
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            choice = input("请选择 (0-3): ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            print("\n当前玩家：")
            self._list_players_text()
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = input("请选择 (0-2): ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称: ").strip()
                player = self.player_manager.create_player(name)
                if player:
                    print("创建成功：%s (编号 %d)" % (player.name, player.player_id))
                else:
                    print("创建失败（名称为空、过长或已存在）。")
            elif choice == "2":
                text = input("请输入要删除的玩家编号: ").strip()
                if not text.isdigit():
                    print("编号必须为数字。")
                    continue
                if self.player_manager.delete_player(int(text)):
                    print("已删除该玩家（其相关对局记录也一并删除）。")
                else:
                    print("未找到该玩家。")
            else:
                print("输入无效。")

    def _switch_style(self):
        current = self.config_manager.get_board_style()
        print("当前样式: %s" % STYLE_NAMES.get(current, current))
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = input("请选择 (0-3): ").strip()
        if choice == "0":
            return
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice not in mapping:
            print("输入无效。")
            return
        style = mapping[choice]
        if self.config_manager.set_board_style(style):
            print("棋盘显示样式已切换为: %s" % STYLE_NAMES[style])
        else:
            print("不支持的样式，可选: %s" % ", ".join(VALID_BOARD_STYLES))

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局与日志数据，并恢复默认配置。")
        confirm = input("如确认清空，请输入 YES: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db_manager.clear_all_data()
        self.config_manager.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
