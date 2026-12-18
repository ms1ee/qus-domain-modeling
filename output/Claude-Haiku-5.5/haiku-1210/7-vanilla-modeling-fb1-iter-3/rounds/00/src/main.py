"""Command line entry point: lobby menu, system configuration and data analysis."""

import os
import sys
import time

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data.analytics import AnalyticsCenter, REPORT_TYPES  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import (  # noqa: E402
    BOARD_STYLES,
    DEFAULT_DB_PATH,
    RUNTIME_DIR,
    ConfigManager,
)

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
PERIOD_NAMES = {"weekly": "按周", "monthly": "按月"}
REPORT_NAMES = {
    "activity_ranking": "近7日活跃度排行",
    "win_rate": "玩家胜率",
    "win_rate_by_period": "分周期胜率(含对手等级)",
    "sequence_patterns": "高频走法序列",
}


def read_choice(prompt, options):
    while True:
        raw = input(prompt).strip()
        if raw in options:
            return raw
        print(f"输入无效，请输入以下编号之一：{' / '.join(options)}")


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class App:
    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db, self.config.max_player_profiles)
        self.analytics = AnalyticsCenter(self.db)
        self._shutdown_done = False

    # ------------------------------------------------------------------
    # Lobby
    # ------------------------------------------------------------------
    def run(self):
        self._show_startup_notice()
        while True:
            self._print_main_menu()
            choice = read_choice("请输入功能编号: ", ["1", "2", "3", "4", "5"])
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            else:
                break
        self.shutdown()

    def shutdown(self):
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self.config.record_exit()
        self.db.close()

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("  1. Start New Battle (开始新对局)")
        print("  2. Continue Battle (继续对局)")
        print("  3. View Historical Data (查看历史数据)")
        print("  4. Data Analysis Center (数据分析中心)")
        print("  5. Exit System (退出系统)")

    def _show_startup_notice(self):
        last_exit = self.config.get_last_exit_time()
        if last_exit:
            print(f"上次退出时间: {format_time(last_exit)}")
        unfinished = self.db.get_unfinished_game()
        if unfinished:
            print(f"提示：存在未完成对局 #{unfinished['game_id']}"
                  f"（{GAME_TYPE_NAMES.get(unfinished['game_type'], unfinished['game_type'])}，"
                  f"{unfinished['player1_name']} vs {unfinished['player2_name']}），"
                  f"可选择 [2] 继续对局恢复。")

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _select_player(self, label, exclude_id=None, allow_create=True):
        """Pick an existing profile (or create one). Returns Player or None."""
        while True:
            profiles = self.players.list_players()
            print(f"\n请选择{label}:")
            if not profiles:
                print("  （暂无玩家档案）")
            for index, profile in enumerate(profiles, start=1):
                print(f"  {index}. {profile.name}")
            can_create = allow_create and len(profiles) < self.players.max_profiles
            if can_create:
                print("  n. 新建玩家")
            print("  0. 返回")
            choice = input("请输入编号: ").strip().lower()
            if choice == "0":
                return None
            if choice == "n" and can_create:
                name = input("请输入新玩家名称: ")
                profile = self.players.create_player(name)
                if profile is None:
                    print("创建失败：名称为空、过长、已存在或已达到玩家数量上限。")
                    continue
                return profile
            if choice.isdigit() and 1 <= int(choice) <= len(profiles):
                profile = profiles[int(choice) - 1]
                if exclude_id and profile.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return profile
            print("输入无效，请重新选择。")

    def start_new_battle(self):
        print("\n请选择操作:")
        print("  1. 五子棋 (Gomoku)")
        print("  2. 中国象棋 (Chinese Chess)")
        print("  3. 系统配置 (System Configuration)")
        print("  0. 返回主菜单")
        choice = read_choice("请输入编号: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        if choice == "3":
            self.system_config()
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("玩家一（五子棋为黑方 / 象棋为红方）")
        if player1 is None:
            return
        player2 = self._select_player("玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.run()

    def continue_battle(self):
        record = self.db.get_unfinished_game()
        if record is None:
            print("当前没有可以继续的未完成对局。")
            return
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家档案缺失，无法恢复该对局。")
            return
        moves = self.db.get_moves(record["game_id"])
        game = self._create_game(record["game_type"], player1, player2)
        game.attach_record(record["game_id"], record["start_time"])
        try:
            game.replay(moves)
        except ValueError as error:
            print(f"对局数据损坏，无法恢复：{error}")
            return
        print(f"已恢复对局 #{record['game_id']}，共 {len(moves)} 手。")
        game.run()

    # ------------------------------------------------------------------
    # Historical data
    # ------------------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n ID | 类型 | 玩家一 vs 玩家二 | 开始时间 | 结束时间 | 手数 | 胜者 | 状态 | 关键走法")
        for game in games:
            moves = [m for m in game["move_sequence"].split(",") if m]
            key_moves = ",".join(moves[:10])
            print(f"{game['game_id']:>3} | {GAME_TYPE_NAMES.get(game['game_type'], game['game_type'])} | "
                  f"{game['player1_name'] or '未知'} vs {game['player2_name'] or '未知'} | "
                  f"{format_time(game['start_time'])} | {format_time(game['end_time'])} | "
                  f"{game['total_moves']} | {game['winner_name'] or '-'} | "
                  f"{'已结束' if game['status'] == 'finished' else '未完成'} | {key_moves}")
        selection = input("\n输入对局ID查看详情（直接回车返回）: ").strip()
        if not selection:
            return
        if not selection.isdigit():
            print("对局ID必须为数字。")
            return
        game = self.db.get_game(int(selection))
        if game is None:
            print("未找到该对局。")
            return
        moves = self.db.get_moves(game["game_id"])
        print(f"\n对局 #{game['game_id']} 详情")
        print(f"  类型: {GAME_TYPE_NAMES.get(game['game_type'], game['game_type'])}")
        print(f"  玩家: {game['player1_name']} vs {game['player2_name']}")
        print(f"  开始: {format_time(game['start_time'])}  结束: {format_time(game['end_time'])}")
        print(f"  总手数: {game['total_moves']}  胜者: {game['winner_name'] or '-'}  状态: {game['status']}")
        print("  走法序列: " + " ".join(moves))
        logs = self.db.get_operation_logs(game["game_id"])
        if logs:
            print("  操作日志:")
            for log in logs:
                print(f"    [{format_time(log['timestamp'])}] {log['operation']}: {log['details'] or ''}")

    # ------------------------------------------------------------------
    # Data analysis center
    # ------------------------------------------------------------------
    @staticmethod
    def _choose_game_type(allow_all=False):
        print("\n请选择游戏类型:")
        print("  1. 五子棋")
        print("  2. 中国象棋")
        if allow_all:
            print("  3. 全部")
        print("  0. 返回")
        options = ["0", "1", "2", "3"] if allow_all else ["0", "1", "2"]
        choice = read_choice("请输入编号: ", options)
        if choice == "0":
            return None
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        return "all"

    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("  1. 近7日对局活跃度排行 (Activity Ranking)")
            print("  2. 玩家胜率统计 (Win Rate)")
            print("  3. 分周期/对手等级胜率 (Win Rate by Period)")
            print("  4. 高频走法序列挖掘 (Sequence Mining)")
            print("  5. 开局热力图 (Opening Heatmap)")
            print("  6. 导出CSV (Export)")
            print("  0. 返回主菜单")
            choice = read_choice("请输入编号: ", ["0", "1", "2", "3", "4", "5", "6"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_win_rate_by_period()
            elif choice == "4":
                self._show_sequence_patterns()
            elif choice == "5":
                self._show_heatmap()
            elif choice == "6":
                self._export_report()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_rankings()
        print(f"\n近{self.analytics.analysis_window_days}日对局频次排行（滑动窗口）:")
        if not ranking:
            print("  近期无对局记录。")
            return
        for item in ranking:
            print(f"  第{item.rank}名  {item.player_name}  对局次数: {item.battle_count_last_7_days}")

    def _show_win_rate(self):
        player = self._select_player("查询玩家", allow_create=False)
        if player is None:
            return
        game_type = self._choose_game_type(allow_all=True)
        if game_type is None:
            return
        selected = None if game_type == "all" else game_type
        rate = self.analytics.get_win_rate(player.player_id, selected)
        label = "全部游戏" if selected is None else GAME_TYPE_NAMES[selected]
        print(f"{player.name} 在 {label} 中的胜率: {rate:.2%}")

    def _show_win_rate_by_period(self):
        player = self._select_player("查询玩家", allow_create=False)
        if player is None:
            return
        print("请选择统计周期: 1. 按周  2. 按月  0. 返回")
        choice = read_choice("请输入编号: ", ["0", "1", "2"])
        if choice == "0":
            return
        period = "weekly" if choice == "1" else "monthly"
        level = input("对手等级过滤(beginner/intermediate/advanced，直接回车表示全部): ").strip() or None
        if level not in (None, "beginner", "intermediate", "advanced"):
            print("对手等级输入无效。")
            return
        stats = self.analytics.get_win_rate_statistics(player.player_id, period=period, opponent_level=level)
        print(f"\n{player.name} {PERIOD_NAMES[period]}胜率统计:")
        if not stats:
            print("  暂无数据。")
            return
        for stat in stats:
            print(f"  {GAME_TYPE_NAMES.get(stat.game_type, stat.game_type)} | {stat.time_period} | "
                  f"对手等级:{stat.opponent_level} | 场次:{stat.total_games} | "
                  f"胜场:{stat.wins} | 胜率:{stat.win_rate:.2%}")

    def _show_sequence_patterns(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        patterns = self.analytics.mine_sequence_patterns(game_type)
        print(f"\n{GAME_TYPE_NAMES[game_type]} 高频开局走法序列（支持度>=2）:")
        if not patterns:
            print("  暂无满足条件的走法序列。")
            return
        for pattern in patterns:
            print(f"  {pattern.move_sequence}  支持度: {pattern.support_count}")

    def _show_heatmap(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print()
        print(heatmap.ascii_output)

    def _export_report(self):
        print("\n请选择导出报表:")
        for index, report in enumerate(REPORT_TYPES, start=1):
            print(f"  {index}. {REPORT_NAMES[report]}")
        print("  0. 返回")
        options = ["0"] + [str(i) for i in range(1, len(REPORT_TYPES) + 1)]
        choice = read_choice("请输入编号: ", options)
        if choice == "0":
            return
        report = REPORT_TYPES[int(choice) - 1]
        game_type = "gomoku"
        if report == "sequence_patterns":
            selected = self._choose_game_type()
            if selected is None:
                return
            game_type = selected
        default_path = os.path.join(RUNTIME_DIR, "exports", f"{report}_{time.strftime('%Y%m%d_%H%M%S')}.csv")
        path = input(f"输出文件路径（回车使用默认 {default_path}）: ").strip() or default_path
        try:
            output = self.analytics.export_csv(report, path, game_type=game_type)
            print(f"导出成功：{output}")
        except (OSError, ValueError) as error:
            print(f"导出失败：{error}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("  1. 玩家档案管理")
            print("  2. 棋盘显示风格")
            print("  3. 清空所有数据")
            print("  0. 返回")
            choice = read_choice("请输入编号: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_board_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            profiles = self.players.list_players()
            print(f"\n玩家档案（{len(profiles)}/{self.players.max_profiles}）:")
            if not profiles:
                print("  （暂无）")
            for index, profile in enumerate(profiles, start=1):
                print(f"  {index}. {profile.name}  (ID: {profile.player_id})  创建于 {format_time(profile.created_at)}")
            print("  c. 新建玩家    d. 删除玩家    0. 返回")
            command = input("请输入操作: ").strip().lower()
            if command == "0":
                return
            if command == "c":
                name = input("请输入玩家名称: ")
                profile = self.players.create_player(name)
                print(f"已创建玩家 {profile.name}。" if profile else "创建失败：名称为空、过长、已存在或已达上限。")
            elif command == "d":
                selection = input("请输入要删除的玩家编号: ").strip()
                if not selection.isdigit() or not 1 <= int(selection) <= len(profiles):
                    print("输入无效。")
                    continue
                profile = profiles[int(selection) - 1]
                confirm = input(f"确认删除玩家 {profile.name}？(y/n): ").strip().lower()
                if confirm != "y":
                    print("已取消删除。")
                elif self.players.delete_player(profile.player_id):
                    print("玩家已删除。")
                else:
                    print("删除失败：该玩家存在未完成的对局。")
            else:
                print("输入无效，请重新输入。")

    def _change_board_style(self):
        current = self.config.get_board_style()
        print(f"\n当前棋盘风格: {STYLE_NAMES.get(current, current)}")
        print("  1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = read_choice("请输入编号: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        if self.config.set_board_style(style):
            print(f"棋盘风格已切换为: {STYLE_NAMES[style]}")
        else:
            print("切换失败。")

    def _clear_all_data(self):
        confirm = input("警告：将清空所有对局、玩家与日志数据并恢复默认配置。输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")


def main():
    app = App()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\n检测到中断，正在保存系统状态...")
    finally:
        app.shutdown()
    print("感谢使用，再见！")


if __name__ == "__main__":
    main()
