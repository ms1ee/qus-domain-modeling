"""Command line menus for the lobby, battles, history, configuration and analysis."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"in_progress": "进行中", "finished": "已结束"}
RESULT_NAMES = {"win": "胜负已分", "draw": "平局", "forfeit": "认输"}
LEVEL_NAMES = {"beginner": "新手", "intermediate": "进阶", "advanced": "高手"}
DEFAULT_EXPORT_PATH = os.path.join(DATA_DIR, "analysis_export.csv")


def _format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class MainMenu:
    """Top-level lobby menu."""

    def __init__(self, db_manager, config_manager):
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- input helpers --------------------------------------------------

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db_manager.list_player_rows()}

    def _name_of(self, player_id, names=None):
        if names is None:
            names = self._player_names()
        return names.get(player_id, "未知玩家#%s" % player_id)

    # ----- lobby ----------------------------------------------------------

    def run(self):
        try:
            self._show_recovery_notice()
            while True:
                self._print_main_menu()
                choice = self._ask("请输入功能编号: ")
                if choice == "1":
                    self._start_new_battle()
                elif choice == "2":
                    self._continue_battle()
                elif choice == "3":
                    self._view_history()
                elif choice == "4":
                    self._analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    return
                else:
                    print("输入无效，请输入 1 到 5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n系统已退出。")

    def _show_recovery_notice(self):
        count = len(self.db_manager.get_unfinished_games())
        if count:
            print("检测到 %d 局未完成的对局，可通过“继续对局”恢复。" % count)

    @staticmethod
    def _print_main_menu():
        print()
        print("==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("------------------------------")

    # ----- battles --------------------------------------------------------

    def _start_new_battle(self):
        print()
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回")
        choice = self._ask("请选择: ")
        if choice == "1":
            self._start_game("gomoku")
        elif choice == "2":
            self._start_game("xiangqi")
        elif choice == "3":
            self._system_config_menu()
        elif choice == "0":
            return
        else:
            print("输入无效，请重新选择。")

    def _start_game(self, game_type):
        player1 = self._select_player("请选择玩家一的编号（输入 n 新建玩家，0 取消）: ")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二的编号（输入 n 新建玩家，0 取消）: ",
                                      exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        result = game.run()
        if result == "suspended":
            print("对局已保存，可在“继续对局”中恢复。")
        else:
            print("对局结束。")

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db_manager, self.config_manager)
        return XiangqiGame(player1, player2, self.db_manager, self.config_manager)

    def _select_player(self, prompt, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            print()
            if players:
                print("现有玩家档案:")
                for player in players:
                    print("  [%d] %s" % (player.player_id, player.name))
            else:
                print("当前没有玩家档案，请输入 n 新建。")
            raw = self._ask(prompt)
            if raw == "0":
                return None
            if raw.lower() == "n":
                name = self._ask("请输入新玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称无效，或玩家档案已满（最多10个）。")
                    continue
                print("已创建玩家 %s（编号 %d）。" % (player.name, player.player_id))
                return player
            if raw.isdigit():
                player = self.player_manager.get_player(int(raw))
                if player is None:
                    print("未找到该编号的玩家，请重新选择。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请输入玩家编号、n 或 0。")

    def _continue_battle(self):
        unfinished = self.db_manager.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print()
        print("未完成的对局:")
        for index, record in enumerate(unfinished, start=1):
            print("  %d. [编号%d] %s  %s vs %s  已走 %d 手  开始于 %s" % (
                index, record["game_id"], GAME_NAMES.get(record["game_type"], "未知"),
                self._name_of(record["player1_id"], names),
                self._name_of(record["player2_id"], names),
                record["total_moves"], _format_time(record["start_time"])))
        raw = self._ask("请选择要继续的对局序号（0 返回）: ")
        if raw == "0":
            return
        if not raw.isdigit() or not (1 <= int(raw) <= len(unfinished)):
            print("输入无效，请输入列表中的序号。")
            return
        record = unfinished[int(raw) - 1]
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局中的玩家档案已被删除，无法恢复该对局。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        game.restore_from_sequence(record["game_id"], record["move_sequence"])
        result = game.run()
        if result == "suspended":
            print("对局已保存。")
        else:
            print("对局结束。")

    # ----- history --------------------------------------------------------

    def _view_history(self):
        games = self.db_manager.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print()
        print("%-6s %-8s %-14s %-14s %-8s %-10s %-12s %-12s %-6s %-8s" % (
            "编号", "类型", "玩家一(红/黑)", "玩家二", "状态", "结果", "开始时间",
            "结束时间", "手数", "胜者"))
        for game in games:
            print("%-6d %-8s %-14s %-14s %-8s %-10s %-12s %-12s %-6d %-8s" % (
                game["game_id"],
                GAME_NAMES.get(game["game_type"], "未知"),
                self._name_of(game["player1_id"], names),
                self._name_of(game["player2_id"], names),
                STATUS_NAMES.get(game["status"], game["status"]),
                RESULT_NAMES.get(game["result"], "-") if game["result"] else "-",
                _format_time(game["start_time"]),
                _format_time(game["end_time"]),
                game["total_moves"],
                self._name_of(game["winner_id"], names) if game["winner_id"] else "-",
            ))
            if game["move_sequence"]:
                print("       走法: %s" % game["move_sequence"])

    # ----- system configuration ------------------------------------------

    def _system_config_menu(self):
        while True:
            print()
            print("---- 系统配置 ----")
            print("1. 创建玩家档案")
            print("2. 删除玩家档案")
            print("3. 查看玩家档案")
            print("4. 切换棋盘显示样式")
            print("5. 清空所有数据")
            print("0. 返回")
            choice = self._ask("请选择: ")
            if choice == "1":
                name = self._ask("请输入玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称无效，或玩家档案已满（最多10个）。")
                else:
                    print("已创建玩家 %s（编号 %d）。" % (player.name, player.player_id))
            elif choice == "2":
                raw = self._ask("请输入要删除的玩家编号: ")
                if raw.isdigit() and self.player_manager.delete_player(int(raw)):
                    print("玩家档案已删除。")
                else:
                    print("删除失败：未找到该玩家编号。")
            elif choice == "3":
                players = self.player_manager.list_players()
                if not players:
                    print("当前没有玩家档案。")
                for player in players:
                    print("  [%d] %s" % (player.player_id, player.name))
            elif choice == "4":
                self._switch_board_style()
            elif choice == "5":
                self._clear_all_data()
            elif choice == "0":
                return
            else:
                print("输入无效，请重新选择。")

    def _switch_board_style(self):
        current = self.config_manager.get_board_style()
        print("当前显示样式: %s" % current)
        print("1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        choice = self._ask("请选择样式: ")
        if choice not in mapping:
            print("输入无效，样式未修改。")
            return
        self.config_manager.set_board_style(mapping[choice])
        if self.config_manager.save():
            print("已切换为 %s 样式。" % mapping[choice])
        else:
            print("样式已切换，但保存配置文件失败。")

    def _clear_all_data(self):
        confirm = self._ask("此操作将删除所有玩家与对战数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db_manager.clear_all_data()
        self.config_manager.reset_to_defaults()
        self.config_manager.save()
        print("所有数据已清空，系统已恢复默认状态。")

    # ----- analysis center ------------------------------------------------

    def _analysis_center(self):
        while True:
            print()
            print("---- 数据分析中心 ----")
            print("1. 近7日活跃度排行")
            print("2. 胜率统计")
            print("3. 开局热力图（五子棋）")
            print("4. 高频走法序列挖掘（五子棋开局）")
            print("5. 导出分析结果为CSV")
            print("0. 返回")
            choice = self._ask("请选择: ")
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                grid = self.analytics.get_opening_heatmap("gomoku")
                print(self.analytics.render_heatmap(grid))
            elif choice == "4":
                self._show_sequence_mining()
            elif choice == "5":
                self._export_analysis()
            elif choice == "0":
                return
            else:
                print("输入无效，请重新选择。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日无对战记录。")
            return
        print("近7日对战频次排行（滑动窗口）:")
        for index, (name, count) in enumerate(ranking, start=1):
            print("  %2d. %-16s %d 局" % (index, name, count))

    def _show_win_rate(self):
        raw_id = self._ask("请输入玩家编号: ")
        if not raw_id.isdigit():
            print("玩家编号无效。")
            return
        player_id = int(raw_id)
        if self.player_manager.get_player(player_id) is None:
            print("未找到该玩家。")
            return
        type_choice = self._ask("对局类型 1.全部 2.五子棋 3.中国象棋: ")
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}.get(type_choice, "invalid")
        period_choice = self._ask("统计周期 1.全部 2.按周(本周) 3.按月(本月): ")
        period = {"1": None, "2": "weekly", "3": "monthly"}.get(period_choice, "invalid")
        level_choice = self._ask("对手等级 1.全部 2.新手 3.进阶 4.高手: ")
        level = {"1": None, "2": "beginner", "3": "intermediate", "4": "advanced"}.get(
            level_choice, "invalid")
        if "invalid" in (game_type, period, level):
            print("输入无效，请重新选择。")
            return
        rate = self.analytics.get_win_rate(player_id, game_type, period, level)
        print("胜率: %.2f%%" % (rate * 100))
        if period is not None:
            print("按%s统计明细:" % ("周" if period == "weekly" else "月"))
            breakdown = self.analytics.get_win_rates_by_period(
                player_id, period, game_type, level)
            if not breakdown:
                print("  暂无数据")
            for key, value in breakdown.items():
                print("  %s: %.2f%%" % (key, value * 100))
        print("玩家当前等级: %s" % LEVEL_NAMES.get(
            self.analytics.get_player_level(player_id), "-"))

    def _show_sequence_mining(self):
        raw = self._ask("最小支持度（出现于多少局，默认2）: ")
        min_support = int(raw) if raw.isdigit() and int(raw) > 0 else 2
        patterns = self.analytics.mine_frequent_sequences("gomoku", min_support=min_support)
        if not patterns:
            print("未挖掘到满足条件的高频走法序列。")
            return
        print("高频开局走法序列（前10手内，PrefixSpan）:")
        for pattern, support in patterns:
            print("  %-30s 支持度: %d" % (" -> ".join(pattern), support))

    def _export_analysis(self):
        raw = self._ask("导出路径（回车使用默认 %s）: " % DEFAULT_EXPORT_PATH)
        path = raw or DEFAULT_EXPORT_PATH
        try:
            self.analytics.export_csv(path)
            print("分析结果已导出到: %s" % os.path.abspath(path))
        except OSError as error:
            print("导出失败: %s" % error)
