"""Command line user interface: main lobby, battles, history, analysis and system configuration."""

import os
import time
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DEFAULT_DATA_DIR

MAIN_MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_OPTIONS = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_LABELS = {"compact": "紧凑模式", "standard": "标准模式", "expanded": "扩展模式"}
LEVEL_LABELS = {"novice": "新手(<5局)", "intermediate": "进阶(5-19局)", "expert": "高手(>=20局)"}


def _fmt_time(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def create_game(game_type, player1, player2, db_manager, config_manager):
    if game_type == "gomoku":
        return GomokuGame(player1, player2, db_manager, config_manager)
    if game_type == "xiangqi":
        return XiangqiGame(player1, player2, db_manager, config_manager)
    return None


class MainMenu:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- main lobby -----
    def run(self):
        self._report_unfinished()
        while True:
            self._print_main_menu()
            choice = input("请输入功能编号 (1-5，输入 C 进入系统配置): ").strip()
            if choice.lower() == "c":
                self.system_config_menu()
                continue
            if not choice.isdigit() or not 1 <= int(choice) <= 5:
                print("输入错误：请输入 1 到 5 之间的数字编号。")
                continue
            index = int(choice)
            if index == 1:
                self.start_new_battle()
            elif index == 2:
                self.continue_battle()
            elif index == 3:
                self.view_history()
            elif index == 4:
                self.analysis_center()
            else:
                self.exit_system()
                return

    def _print_main_menu(self):
        print("\n" + "=" * 44)
        print("        棋类对战与数据统计系统")
        print("=" * 44)
        for index, label in enumerate(MAIN_MENU_ITEMS, 1):
            print("  %d. %s" % (index, label))
        print("=" * 44)

    def _report_unfinished(self):
        battle = self.db.find_open_battle()
        if battle is not None:
            print("检测到未完成的对局 #%d（%s），可选择“继续对局”进行数据恢复。"
                  % (battle["battle_id"], GAME_LABELS.get(battle["game_type"], battle["game_type"])))

    def exit_system(self):
        self.config.set_last_exit_time(time.time())
        print("感谢使用，再见！")

    # ----- battles -----
    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        player1 = self._choose_player("请选择玩家一（五子棋为黑子先手；象棋为红方先手）")
        if player1 is None:
            return
        player2 = self._choose_player("请选择玩家二", exclude=player1.player_id)
        if player2 is None:
            return
        game = create_game(game_type, player1, player2, self.db, self.config)
        game.run()

    def continue_battle(self):
        battle = self.db.find_open_battle()
        if battle is None:
            self.config.set_unfinished_battle_id(None)
            print("没有可以继续的未完成对局。")
            return
        player1 = self.player_manager.get_player(battle["player1_id"])
        player2 = self.player_manager.get_player(battle["player2_id"])
        if player1 is None or player2 is None:
            print("错误：对局中的玩家数据缺失，无法恢复。")
            return
        game = create_game(battle["game_type"], player1, player2, self.db, self.config)
        if game is None or not game.resume(battle["battle_id"]):
            print("错误：对局数据恢复失败。")
            return
        print("已恢复对局 #%d，已加载 %d 步。" % (battle["battle_id"], len(game.active_moves())))
        game.run()

    def _choose_game_type(self):
        while True:
            print("\n请选择对局类型：")
            print("  1. 五子棋")
            print("  2. 中国象棋")
            print("  0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            print("输入错误：请输入 0、1 或 2。")

    def _choose_player(self, title, exclude=None):
        while True:
            players = self.player_manager.list_players()
            if not players:
                print("当前没有玩家，请先创建玩家。")
                self._player_menu()
                if not self.player_manager.list_players():
                    return None
                continue
            print("\n" + title)
            for player in players:
                print("  %s  %s" % (player.player_id, player.name))
            raw = input("输入玩家ID选择，m=玩家管理，b=返回: ").strip()
            if raw.lower() == "b":
                return None
            if raw.lower() == "m":
                self._player_menu()
                continue
            player = self.player_manager.get_player(raw.upper())
            if player is None:
                print("错误：未找到该玩家ID，请重新输入。")
                continue
            if exclude is not None and player.player_id == exclude:
                print("错误：两名玩家不能相同。")
                continue
            return player

    # ----- history -----
    def view_history(self):
        battles = self.db.list_battles()
        if not battles:
            print("暂无历史对局记录。")
            return
        print("\n%-5s %-8s %-12s %-12s %-19s %-19s %5s %-14s %-10s %s" % (
            "ID", "类型", "玩家一", "玩家二", "开始时间", "结束时间", "步数", "结果", "状态", "关键走法"))
        for b in battles:
            if b["winner_id"] is None:
                result = "平局" if b["status"] == "finished" else "未结束"
            else:
                winner_name = b["player1_name"] if b["winner_id"] == b["player1_id"] else b["player2_name"]
                result = "%s胜" % winner_name
            print("%-5d %-8s %-12s %-12s %-19s %-19s %5d %-14s %-10s %s" % (
                b["battle_id"], GAME_LABELS.get(b["game_type"], b["game_type"]),
                b["player1_name"] or b["player1_id"], b["player2_name"] or b["player2_id"],
                _fmt_time(b["start_time"]), _fmt_time(b["end_time"]), b["total_moves"],
                result, b["status"], b["key_move_sequence"]))

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n===== 数据分析中心 =====")
            print("  1. 7日对战频次排名")
            print("  2. 胜率统计")
            print("  3. 开局热力图")
            print("  4. 高频走法模式挖掘")
            print("  5. 导出分析结果 (CSV)")
            print("  0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._show_patterns()
            elif choice == "5":
                self._export_analysis()
            else:
                print("输入错误：请输入 0 到 5 之间的数字。")

    def _ask_game_type_optional(self):
        print("  1. 五子棋  2. 中国象棋  0. 全部")
        choice = input("请选择对局类型: ").strip()
        return {"1": "gomoku", "2": "xiangqi", "0": None}.get(choice, "invalid")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天内没有对战记录。")
            return
        print("最近7天对战频次排名（滑动窗口）：")
        for rank, (name, count) in enumerate(ranking, 1):
            print("  %2d. %-12s %d 局" % (rank, name, count))

    def _show_win_rate(self):
        player_id = input("请输入玩家ID: ").strip().upper()
        player = self.player_manager.get_player(player_id)
        if player is None:
            print("错误：未找到该玩家。")
            return
        game_type = self._ask_game_type_optional()
        if game_type == "invalid":
            print("输入错误。")
            return
        total = self.analytics.get_battle_count(player_id, game_type)
        if total == 0:
            print("该玩家暂无已完成的对局。")
            return
        print("%s 总胜率: %.2f%%（%d 局）" % (player.name,
              self.analytics.get_win_rate(player_id, game_type) * 100, total))
        for period in ("weekly", "monthly"):
            print("按%s统计：" % ("周" if period == "weekly" else "月"))
            for key, rate in self.analytics.get_win_rate_by_period(player_id, game_type, period).items():
                print("  %-12s %.2f%%" % (key, rate * 100))
        print("按对手等级统计：")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player_id, game_type).items():
            print("  %-16s %.2f%%" % (LEVEL_LABELS.get(level, level), rate * 100))

    def _ask_fixed_game_type(self):
        choice = input("请选择对局类型 (1=五子棋, 2=中国象棋): ").strip()
        return {"1": "gomoku", "2": "xiangqi"}.get(choice)

    def _show_heatmap(self):
        game_type = self._ask_fixed_game_type()
        if game_type is None:
            print("输入错误。")
            return
        print(self.analytics.build_opening_heatmap(game_type))

    def _show_patterns(self):
        game_type = self._ask_fixed_game_type()
        if game_type is None:
            print("输入错误。")
            return
        patterns = self.analytics.mine_opening_patterns(game_type)
        if not patterns:
            print("暂无足够的开局数据进行模式挖掘。")
            return
        print("高频开局序列（PrefixSpan）：")
        for pattern, support in patterns[:20]:
            print("  %s  (支持度 %d)" % (pattern, support))

    def _export_analysis(self):
        default_path = os.path.join(DEFAULT_DATA_DIR, "exports",
                                    "analysis_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M%S"))
        raw = input("导出路径（回车使用默认路径 %s）: " % default_path).strip()
        path = raw or default_path
        try:
            result = self.analytics.export_csv(path)
        except OSError as exc:
            print("导出失败：%s" % exc)
            return
        print("分析结果已导出至：%s" % result)

    # ----- system configuration -----
    def system_config_menu(self):
        while True:
            print("\n===== 系统配置 =====")
            print("  当前棋盘风格: %s" % STYLE_LABELS.get(self.config.get_display_style()))
            print("  1. 玩家管理")
            print("  2. 棋盘显示风格切换")
            print("  3. 清空全部数据（恢复默认状态）")
            print("  0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._player_menu()
            elif choice == "2":
                self._style_menu()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入错误：请输入 0 到 3 之间的数字。")

    def _player_menu(self):
        while True:
            players = self.player_manager.list_players()
            print("\n===== 玩家管理 =====")
            if not players:
                print("  （暂无玩家）")
            for player in players:
                print("  %s  %s" % (player.player_id, player.name))
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家昵称（1-20 个字符）: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：昵称为空、超过 20 个字符或已存在。")
                else:
                    print("已创建玩家 %s（%s）" % (player.player_id, player.name))
            elif choice == "2":
                player_id = input("请输入要删除的玩家ID: ").strip().upper()
                if self.player_manager.delete_player(player_id):
                    print("已删除玩家 %s" % player_id)
                else:
                    print("错误：未找到该玩家ID。")
            else:
                print("输入错误：请输入 0、1 或 2。")

    def _style_menu(self):
        print("\n棋盘显示风格：")
        print("  1. 紧凑模式 (compact)")
        print("  2. 标准模式 (standard)")
        print("  3. 扩展模式 (expanded)")
        choice = input("请选择: ").strip()
        style = STYLE_OPTIONS.get(choice)
        if style is None:
            print("输入错误：请输入 1、2 或 3。")
            return
        self.config.set_display_style(style)
        print("已切换为%s。" % STYLE_LABELS[style])

    def _clear_all_data(self):
        confirm = input("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")
