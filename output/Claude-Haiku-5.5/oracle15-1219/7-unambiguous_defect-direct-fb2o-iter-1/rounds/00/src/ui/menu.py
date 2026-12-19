"""Command line lobby, data statistics views and system settings."""

import os
import time

from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑模式", "standard": "标准模式", "expanded": "扩展模式"}
INVALID_INPUT_MSG = "输入无效，请输入菜单中列出的数字编号。"


def format_timestamp(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class MainMenu:
    """Top-level lobby of the system."""

    def __init__(self, db_manager, config_manager, player_manager, analytics):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("  1. 开始新对局")
        print("  2. 继续对局")
        print("  3. 查看历史数据")
        print("  4. 数据分析中心")
        print("  5. 退出系统")
        print("  (输入 S 进入系统设置)")

    def run(self):
        self._report_unfinished()
        while True:
            self._print_main_menu()
            choice = self._ask("请输入功能编号 (1-5): ")
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                print("感谢使用，再见！")
                return
            elif choice.lower() in ("s", "设置"):
                self.system_settings()
            else:
                print(INVALID_INPUT_MSG)

    def _report_unfinished(self):
        rows = self.db.get_unfinished_games()
        if rows:
            ids = ", ".join(str(row["game_id"]) for row in rows)
            print(f"检测到 {len(rows)} 个未完成对局(编号: {ids})，可通过“继续对局”恢复。")

    def _name_of(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player.name if player else str(player_id)

    # ----- battles -----
    def start_new_battle(self):
        game_type = self._choose_game()
        if game_type is None:
            return
        first = self._choose_player("请选择先手玩家" + (" (红方)" if game_type == "xiangqi" else " (黑棋)"))
        if first is None:
            return
        second = self._choose_player("请选择后手玩家", exclude=first)
        if second is None:
            return
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        game.run(input)

    def _choose_game(self):
        print("请选择游戏类型:\n  1. 五子棋\n  2. 中国象棋\n  0. 返回")
        while True:
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return None
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            print(INVALID_INPUT_MSG)

    def _choose_player(self, title, exclude=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n{title}:")
            if not players:
                print("  (暂无玩家)")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            choice = self._ask("输入玩家编号选择，输入 N 新建玩家，输入 0 返回: ")
            if choice == "0":
                return None
            if choice.lower() == "n":
                player = self._create_player()
                if player is not None:
                    return player
                continue
            if not choice.isdigit():
                print(INVALID_INPUT_MSG)
                continue
            player = self.player_manager.get_player(int(choice))
            if player is None:
                print("未找到该玩家编号。")
                continue
            if exclude is not None and player.player_id == exclude.player_id:
                print("该玩家已作为先手，请选择另一位玩家。")
                continue
            return player

    def _create_player(self):
        name = self._ask("请输入新玩家名称(1-12个字符，不含空格): ")
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称无效、已存在或已达到玩家数量上限。")
        else:
            print(f"玩家 {player.name} 创建成功，编号 {player.player_id}。")
        return player

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("当前没有可恢复的未完成对局。")
            return
        print("未完成对局:")
        for row in rows:
            print(
                f"  [{row['game_id']}] {GAME_NAMES.get(row['game_type'], row['game_type'])}  "
                f"{self._name_of(row['player1_id'])} vs {self._name_of(row['player2_id'])}  "
                f"手数 {row['total_moves']}  最后更新 {format_timestamp(row['updated_time'])}"
            )
        choice = self._ask("请输入要恢复的对局编号(0返回): ")
        if choice == "0":
            return
        row = next((r for r in rows if str(r["game_id"]) == choice), None)
        if row is None:
            print(INVALID_INPUT_MSG)
            return
        player1 = self.player_manager.get_player(row["player1_id"])
        player2 = self.player_manager.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.resume(row["game_id"], self.db.get_game_moves(row["game_id"]))
        except ValueError:
            print("对局数据损坏，无法恢复。")
            return
        game.run(input)

    # ----- history -----
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print(f"\n{'编号':<6}{'类型':<8}{'玩家1':<12}{'玩家2':<12}{'开始时间':<18}"
              f"{'结束时间':<18}{'手数':<6}{'胜者':<12}{'状态':<8}")
        for row in rows:
            print(
                f"{row['game_id']:<6}{GAME_NAMES.get(row['game_type'], row['game_type']):<8}"
                f"{str(row['player1_name']):<12}{str(row['player2_name']):<12}"
                f"{format_timestamp(row['start_time']):<18}{format_timestamp(row['end_time']):<18}"
                f"{row['total_moves']:<6}{str(row['winner_name'] or '-'):<12}{row['status']:<8}"
            )
        choice = self._ask("输入对局编号查看走法详情，直接回车返回: ")
        if choice.isdigit():
            detail = next((r for r in rows if r["game_id"] == int(choice)), None)
            if detail is None:
                print("未找到该对局。")
            else:
                print(f"对局 {choice} 走法: {detail['move_sequence'] or '(无走法记录)'}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("  1. 7日对战频次排行")
            print("  2. 胜率统计")
            print("  3. 开局热力图与高频走法序列")
            print("  4. 导出分析结果(CSV)")
            print("  0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening_heatmap()
            elif choice == "4":
                self._export_analysis()
            else:
                print(INVALID_INPUT_MSG)

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天内暂无对战记录。")
            return
        print("排名  玩家            7日对战次数")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index:<6}{name:<16}{count}")

    def _pick_existing_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return None
        for player in players:
            print(f"  [{player.player_id}] {player.name}")
        choice = self._ask("请输入玩家编号(0返回): ")
        if not choice.isdigit() or choice == "0":
            return None
        player = self.player_manager.get_player(int(choice))
        if player is None:
            print("未找到该玩家编号。")
        return player

    def _show_win_rates(self):
        player = self._pick_existing_player()
        if player is None:
            return
        pid = player.player_id
        print(f"\n玩家 {player.name} 胜率统计:")
        print(f"  总体胜率: {self.analytics.get_win_rate(pid):.2%}")
        for game_type, name in GAME_NAMES.items():
            print(f"  {name}胜率: {self.analytics.get_win_rate(pid, game_type):.2%}")
        print("  按周统计:")
        for label, games, rate in self.analytics.get_win_rate_by_period(pid, "weekly"):
            print(f"    {label}: {games}局, 胜率 {rate:.2%}")
        print("  按月统计:")
        for label, games, rate in self.analytics.get_win_rate_by_period(pid, "monthly"):
            print(f"    {label}: {games}局, 胜率 {rate:.2%}")
        print("  按对手等级统计:")
        from data.analytics import LEVEL_LABELS, OPPONENT_LEVELS
        levels = self.analytics.get_win_rate_by_opponent_level(pid)
        for level in OPPONENT_LEVELS:
            entry = levels[level]
            print(f"    {LEVEL_LABELS[level]}: {entry['games']}局, 胜率 {entry['win_rate']:.2%}")

    def _show_opening_heatmap(self):
        result = self.analytics.get_opening_heatmap("gomoku")
        print("\n五子棋开局热力图:")
        print(result["ascii"])
        if not result["patterns"]:
            print("暂无足够的开局数据生成高频序列。")
            return
        print("高频开局走法序列:")
        for sequence, support in result["patterns"]:
            print(f"  {' -> '.join(sequence)}  (出现于 {support} 局)")

    def _export_analysis(self):
        default_path = os.path.join(os.path.dirname(self.config.get_db_path()), "analysis_report.csv")
        path = self._ask(f"请输入导出路径(默认 {default_path}): ") or default_path
        try:
            self.analytics.export_csv(path)
            print(f"分析结果已导出到: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ----- system settings -----
    def system_settings(self):
        while True:
            style = STYLE_NAMES.get(self.config.get_display_style(), "标准模式")
            print("\n========== 系统设置 ==========")
            print("  1. 玩家管理")
            print(f"  2. 棋盘显示风格切换 (当前: {style})")
            print("  3. 清空全部数据(恢复默认状态)")
            print("  0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print(INVALID_INPUT_MSG)

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n---------- 玩家管理 ----------")
            if not players:
                print("  (暂无玩家)")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            print("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._create_player()
            elif choice == "2":
                target = self._ask("请输入要删除的玩家编号: ")
                if not target.isdigit():
                    print(INVALID_INPUT_MSG)
                    continue
                if self.player_manager.delete_player(int(target)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或仍有未完成的对局。")
            else:
                print(INVALID_INPUT_MSG)

    def _switch_style(self):
        current = STYLE_NAMES.get(self.config.get_display_style(), "标准模式")
        print(f"当前显示风格: {current}\n  1. 紧凑模式\n  2. 标准模式\n  3. 扩展模式\n  0. 取消")
        choice = self._ask("请选择: ")
        if choice == "0":
            return
        if choice in STYLE_CHOICES:
            self.config.set_display_style(STYLE_CHOICES[choice])
            print(f"已切换为{STYLE_NAMES[STYLE_CHOICES[choice]]}。")
        else:
            print(INVALID_INPUT_MSG)

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局与日志数据，并恢复默认设置。")
        if self._ask("请输入 YES 确认: ") != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
