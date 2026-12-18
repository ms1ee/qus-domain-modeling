"""Command line menus: main menu, lobby actions, system configuration and analysis."""
from datetime import datetime

from data.analytics import AnalyticsCenter
from data.database import STATUS_IN_PROGRESS
from game.common import RESULT_TEXT
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES

MAIN_MENU_OPTIONS = (
    (1, "Start New Battle"),
    (2, "Continue Battle"),
    (3, "View Historical Data"),
    (4, "Data Analysis Center"),
    (5, "Exit System"),
)
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋", "": "全部"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}
FIRST_SIDE_PROMPT = {"gomoku": "黑方（先手）", "xiangqi": "红方（先手）"}


def _ask(prompt):
    return input(prompt).strip()


def _fmt_time(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def _fmt_rate(rate):
    return f"{rate * 100:.2f}%"


class MainMenu:
    """Top-level interactive menu of the system."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- main loop ---------------------------------------------------------
    def run(self):
        self._report_unfinished()
        while True:
            self._show_main_menu()
            choice = _ask("请输入功能编号 (1-5，输入 c 进入系统配置) > ").lower()
            if choice == "c":
                self.system_config()
                continue
            if not choice.isdigit() or int(choice) not in range(1, 6):
                print("输入错误：请输入 1 到 5 之间的数字编号。")
                continue
            option = int(choice)
            if option == 1:
                self.start_new_battle()
            elif option == 2:
                self.continue_battle()
            elif option == 3:
                self.view_history()
            elif option == 4:
                self.analysis_center()
            else:
                self.config.save()
                print("感谢使用，再见！")
                return

    def _show_main_menu(self):
        print("\n" + "=" * 44)
        print("          棋类对战与数据统计系统")
        print("=" * 44)
        for number, label in MAIN_MENU_OPTIONS:
            print(f"  {number}. {label}")
        print("=" * 44)

    def _report_unfinished(self):
        battle_id = self.config.get_unfinished_battle()
        if battle_id is None:
            return
        row = self.db.get_game(battle_id)
        if row is None or row["status"] != STATUS_IN_PROGRESS:
            self.config.set_unfinished_battle(None)
            return
        print(f"检测到上次未完成的对局 #{battle_id}（{GAME_NAMES.get(row['game_type'], '')}），"
              f"可选择 2 继续对局。")

    # ----- player selection --------------------------------------------------
    def _print_players(self):
        players = self.players.list_players()
        if not players:
            print("（暂无玩家，请输入名称创建新玩家）")
            return
        for player in players:
            print(f"  [{player.player_id}] {player.name}")

    def select_player(self, prompt):
        while True:
            print()
            self._print_players()
            text = _ask(f"{prompt}（输入编号选择，输入新名称创建，输入 b 返回）> ")
            if text.lower() == "b":
                return None
            if not text:
                print("输入不能为空。")
                continue
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("错误：未找到该编号的玩家。")
                    continue
                return player
            player = self.players.get_player_by_name(text) or self.players.create_player(text)
            if player is None:
                print("错误：玩家名称无效（1-20 个字符，不可全为数字）。")
                continue
            return player

    # ----- lobby actions -----------------------------------------------------
    def start_new_battle(self):
        print("请选择棋类： 1. 五子棋  2. 中国象棋  0. 返回")
        choice = _ask("> ")
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入错误：请输入 0、1 或 2。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        p1 = self.select_player(f"选择{FIRST_SIDE_PROMPT[game_type]}玩家")
        if p1 is None:
            return
        p2 = self.select_player("选择后手玩家")
        if p2 is None:
            return
        if p2.player_id == p1.player_id:
            print("错误：两名玩家不能相同。")
            return
        game = GAME_CLASSES[game_type](p1, p2, self.db, self.config)
        game.run()

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        print("\n未完成的对局：")
        for row in rows:
            print(f"  #{row['game_id']} {GAME_NAMES.get(row['game_type'], '')}  "
                  f"{row['player1_name']} vs {row['player2_name']}  "
                  f"开始于 {_fmt_time(row['start_time'])}  已走 {row['total_moves']} 手")
        text = _ask("请输入要继续的对局编号（输入 b 返回）> ")
        if text.lower() == "b":
            return
        if not text.isdigit():
            print("输入错误：请输入对局编号。")
            return
        row = next((r for r in rows if r["game_id"] == int(text)), None)
        if row is None:
            print("错误：未找到该未完成的对局。")
            return
        p1 = self.players.get_player(row["player1_id"])
        p2 = self.players.get_player(row["player2_id"])
        if p1 is None or p2 is None:
            print("错误：对局玩家数据缺失，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](p1, p2, self.db, self.config)
        try:
            game.resume(row)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        game.run()

    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print("\n编号 | 棋类 | 对战双方 | 开始时间 | 结束时间 | 总步数 | 结果 | 获胜方 | 状态 | 关键走法")
        for row in rows:
            result = RESULT_TEXT.get(row["victory_result"], row["victory_result"] or "-")
            print(f"#{row['game_id']} | {GAME_NAMES.get(row['game_type'], '')} | "
                  f"{row['player1_name']} vs {row['player2_name']} | "
                  f"{_fmt_time(row['start_time'])} | {_fmt_time(row['end_time'])} | "
                  f"{row['total_moves']} | {result} | {row['winner_name'] or '-'} | "
                  f"{row['status']} | {row['key_move_sequence'] or '-'}")
        text = _ask("输入对局编号查看详细记录（回车返回）> ")
        if text.isdigit():
            self._show_game_detail(int(text))

    def _show_game_detail(self, game_id):
        row = self.db.get_game(game_id)
        if row is None:
            print("错误：未找到该对局。")
            return
        print(f"\n对局 #{row['game_id']} 详细记录")
        print(f"  棋类：{GAME_NAMES.get(row['game_type'], '')}")
        print(f"  玩家：{row['player1_name']} vs {row['player2_name']}")
        print(f"  开始：{_fmt_time(row['start_time'])}  结束：{_fmt_time(row['end_time'])}")
        print(f"  总步数：{row['total_moves']}  状态：{row['status']}")
        print(f"  结果：{RESULT_TEXT.get(row['victory_result'], row['victory_result'] or '-')}")
        print(f"  完整走法：{row['move_sequence'] or '-'}")
        print("  操作日志：")
        for log in self.db.get_operation_logs(game_id):
            print(f"    {_fmt_time(log['timestamp'])} [{log['operation_type']}] {log['details']}")

    # ----- data analysis center ---------------------------------------------
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("  1. 7日对局频率排行")
            print("  2. 胜率统计")
            print("  3. 开局走法挖掘与热力图")
            print("  4. 导出分析结果 (CSV)")
            print("  0. 返回主菜单")
            choice = _ask("请选择 > ")
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_analysis()
            else:
                print("输入错误：请输入 0 到 4 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近 7 天没有对局记录。")
            return
        print("排名 | 玩家 | 近7日对局数")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"{rank:>4} | {name} | {count}")

    def _ask_game_type(self):
        text = _ask("棋类（1 五子棋 / 2 中国象棋 / 回车 全部）> ")
        if text == "1":
            return "gomoku"
        if text == "2":
            return "xiangqi"
        return None

    def _show_win_rates(self):
        text = _ask("请输入玩家编号 > ")
        if not text.isdigit():
            print("输入错误：请输入玩家编号。")
            return
        player = self.players.get_player(int(text))
        if player is None:
            print("错误：未找到该玩家。")
            return
        game_type = self._ask_game_type()
        print(f"\n玩家 {player.name} 的胜率（{GAME_NAMES[game_type or '']}）："
              f"{_fmt_rate(self.analytics.get_win_rate(player.player_id, game_type))}")
        for period in ("weekly", "monthly"):
            rows = [r for r in self.analytics.get_win_rate_by_period(game_type, period)
                    if r["player"] == player.name]
            print(f"  按{'周' if period == 'weekly' else '月'}统计：")
            if not rows:
                print("    暂无数据")
            for r in rows:
                print(f"    {r['period']}: {r['wins']}/{r['battles']} 胜，胜率 {_fmt_rate(r['win_rate'])}")
        print("  按对手水平统计：")
        level_names = {"novice": "新手", "intermediate": "中级", "expert": "高手"}
        for level, stat in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            print(f"    {level_names[level]}：{stat['battles']} 场，胜率 {_fmt_rate(stat['win_rate'])}")

    def _show_opening_analysis(self):
        game_type = self._ask_game_type()
        if game_type is None:
            print("请选择具体棋类（五子棋或中国象棋）以生成热力图。")
            return
        patterns = self.analytics.get_move_patterns(game_type)
        print(f"\n高频走法序列（{GAME_NAMES[game_type]}，前 10 手，支持度 >= 2）：")
        if not patterns:
            print("  暂无满足条件的高频序列。")
        for pattern, support in patterns:
            print(f"  {pattern}  (支持度 {support})")
        print()
        print(self.analytics.get_opening_heatmap(game_type))

    def _export_analysis(self):
        print("导出内容： 1. 7日对局频率排行  2. 胜率统计（按月）")
        choice = _ask("> ")
        path = _ask("请输入导出文件路径（回车使用默认值）> ")
        if choice == "1":
            path = path or "activity_ranking.csv"
            self.analytics.export_activity_ranking(path, 7)
        elif choice == "2":
            path = path or "win_rates.csv"
            self.analytics.export_win_rates(path, None, "monthly")
        else:
            print("输入错误：请输入 1 或 2。")
            return
        print(f"分析结果已导出至：{path}")

    # ----- system configuration ---------------------------------------------
    def system_config(self):
        while True:
            print("\n----- 系统配置 -----")
            print("  1. 管理玩家")
            print("  2. 切换棋盘显示样式（当前：" +
                  STYLE_NAMES.get(self.config.get_display_style(), "标准") + "）")
            print("  3. 清空所有数据")
            print("  0. 返回主菜单")
            choice = _ask("请选择 > ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入错误：请输入 0 到 3 之间的数字。")

    def _manage_players(self):
        while True:
            print("\n玩家列表：")
            self._print_players()
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = _ask("请选择 > ")
            if choice == "0":
                return
            if choice == "1":
                name = _ask("请输入玩家名称 > ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称无效（1-20 个字符，不可全为数字）或已存在。")
                else:
                    print(f"已创建玩家 [{player.player_id}] {player.name}")
            elif choice == "2":
                text = _ask("请输入要删除的玩家编号 > ")
                if not text.isdigit():
                    print("输入错误：请输入玩家编号。")
                elif self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在或存在对局记录。")
            else:
                print("输入错误：请输入 0、1 或 2。")

    def _switch_style(self):
        print("棋盘显示样式： 1. 紧凑  2. 标准  3. 展开")
        choice = _ask("> ")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        style = mapping.get(choice)
        if style not in DISPLAY_STYLES:
            print("输入错误：请输入 1、2 或 3。")
            return
        if self.config.set_display_style(style):
            print(f"已切换为{STYLE_NAMES[style]}模式。")
        else:
            print("保存配置失败。")

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局记录和日志，并恢复默认配置。")
        if _ask("请输入 YES 确认清空 > ") != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")
