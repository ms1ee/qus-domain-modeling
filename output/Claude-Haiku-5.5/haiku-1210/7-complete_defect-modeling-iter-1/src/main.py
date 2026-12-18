"""Command line entry point for the board game battle and data statistics system."""

import os
import sys
import time

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.database import DatabaseManager  # noqa: E402
from data.analytics import AnalyticsCenter  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import ConfigManager, DISPLAY_STYLES  # noqa: E402

DEFAULT_DB_PATH = os.environ.get("BOARD_GAME_DB", os.path.join(os.getcwd(), "board_game.db"))
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {"win": "胜利", "draw": "平局", "forfeit": "认输", None: "-"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}


def fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def ask_choice(prompt, valid):
    while True:
        value = input(prompt).strip()
        if value in valid:
            return value
        print("输入无效，请输入有效的选项编号: " + "/".join(valid))


def ask_int(prompt, low, high):
    while True:
        value = input(prompt).strip()
        if value.isdigit() and low <= int(value) <= high:
            return int(value)
        print(f"输入无效，请输入 {low}-{high} 之间的数字。")


class BoardGameApp:
    """Main application controller with menus."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------
    # Main menu
    # ------------------------------------------------------------------
    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("（输入 c 进入系统配置）")

    def run(self):
        print("欢迎使用棋类对战与数据统计系统")
        self._check_unfinished()
        try:
            while True:
                self._print_main_menu()
                choice = input("请输入功能编号: ").strip().lower()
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
                    break
                elif choice == "c":
                    self.system_config()
                else:
                    print("输入错误：请输入 1-5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，系统已安全退出，未完成对局已自动保存。")
        finally:
            self.db.close()

    def _check_unfinished(self):
        row = self.db.get_ongoing_game()
        if row is not None:
            print(f"检测到未完成对局（编号 {row['game_id']}，{GAME_NAMES.get(row['game_type'], row['game_type'])}，"
                  f"已保存 {row['total_moves']} 步），可通过“继续对局”恢复。")

    # ------------------------------------------------------------------
    # Battles
    # ------------------------------------------------------------------
    def _print_players(self, players):
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name}")

    def _select_players(self):
        players = self.players.list_players()
        if len(players) < 2:
            print("玩家数量不足，请先在系统配置中创建至少两名玩家。")
            return None
        self._print_players(players)
        first = ask_int("请选择先手玩家编号: ", 1, len(players))
        while True:
            second = ask_int("请选择后手玩家编号: ", 1, len(players))
            if second != first:
                break
            print("两名玩家不能相同，请重新选择。")
        return players[first - 1], players[second - 1]

    def _play(self, game):
        result = game.run()
        if result == "suspended":
            print("对局已暂存，可通过“继续对局”恢复。")
        else:
            print(f"本局结果: {RESULT_NAMES.get(result, result)}")

    def start_new_battle(self):
        print("1. 五子棋\n2. 中国象棋\n0. 返回")
        choice = ask_choice("请选择棋类: ", ("0", "1", "2"))
        if choice == "0":
            return
        pair = self._select_players()
        if pair is None:
            return
        player1, player2 = pair
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        self._play(game)

    def continue_battle(self):
        row = self.db.get_ongoing_game()
        if row is None:
            print("没有可继续的未完成对局。")
            return
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复该对局。")
            return
        game_class = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = game_class(player1, player2, self.db, self.config)
        game.game_id = row["game_id"]
        game.start_time = row["start_time"]
        print(f"恢复对局 {row['game_id']}，已保存 {row['total_moves']} 步。")
        try:
            game.restore_from_sequence(row["move_sequence"])
        except ValueError as error:
            print(f"恢复失败: {error}")
            return
        self._play(game)

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        print(f"{'编号':<6}{'棋类':<10}{'对战双方':<24}{'开始时间':<21}{'结束时间':<21}"
              f"{'步数':<6}{'胜者':<10}{'结果':<8}{'状态':<8}")
        for row in rows:
            winner = names.get(row["winner_id"], "-") if row["winner_id"] else "-"
            versus = f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')}"
            print(f"{row['game_id']:<6}{GAME_NAMES.get(row['game_type'], row['game_type']):<10}"
                  f"{versus:<24}{fmt_time(row['start_time']):<21}{fmt_time(row['end_time']):<21}"
                  f"{row['total_moves']:<6}{winner:<10}{RESULT_NAMES.get(row['result'], '-'):<8}"
                  f"{STATUS_NAMES.get(row['status'], row['status']):<8}")
        game_id = input("输入对局编号查看操作日志（回车返回）: ").strip()
        if not game_id:
            return
        if not game_id.isdigit():
            print("对局编号无效。")
            return
        logs = self.db.get_operation_logs(int(game_id))
        if not logs:
            print("该对局没有操作日志。")
            return
        for log in logs:
            print(f"[{fmt_time(log['timestamp'])}] {log['operation_type']}: {log['description']}")

    # ------------------------------------------------------------------
    # Analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("1. 近7日对局活跃度排行")
            print("2. 胜率统计")
            print("3. 开局热力图")
            print("4. 高频走法序列挖掘")
            print("5. 导出分析结果为CSV")
            print("0. 返回主菜单")
            choice = ask_choice("请选择功能编号: ", ("0", "1", "2", "3", "4", "5"))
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
                self._export_menu()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日内暂无对局数据。")
            return
        print("近7日对局频次排行:")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name}: {count} 局")

    def _choose_game_type(self):
        print("棋类范围: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = ask_choice("请选择: ", ("1", "2", "3"))
        return {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        self._print_players(players)
        index = ask_int("请选择玩家编号: ", 1, len(players))
        player = players[index - 1]
        game_type = self._choose_game_type()
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 的总胜率: {rate:.2%}")
        for start, total, wins, period_rate in self.analytics.get_win_rate_by_period(
                player.player_id, game_type, "weekly")[-5:]:
            print(f"  周起始 {start}: {wins}/{total} 胜率 {period_rate:.2%}")
        for level, (total, level_rate) in self.analytics.get_win_rate_by_opponent_level(
                player.player_id, game_type).items():
            print(f"  对手水平 {level}: {total} 局，胜率 {level_rate:.2%}")

    def _show_heatmap(self):
        print("1. 五子棋  2. 中国象棋")
        choice = ask_choice("请选择棋类: ", ("1", "2"))
        game_type = "gomoku" if choice == "1" else "xiangqi"
        print(self.analytics.get_opening_heatmap(game_type))

    def _show_patterns(self):
        game_type = self._choose_game_type()
        patterns = self.analytics.get_move_sequence_patterns(game_type=game_type)
        if not patterns:
            print("暂无足够的走法数据进行序列挖掘。")
            return
        print("高频开局走法序列（序列, 支持度）:")
        for sequence, support in patterns:
            print(f"  {sequence}  支持度={support}")

    def _export_menu(self):
        print("1. 导出近7日活跃度排行  2. 导出全部玩家胜率")
        choice = ask_choice("请选择导出内容: ", ("1", "2"))
        if choice == "1":
            path = input("请输入导出文件名（默认 activity_ranking.csv）: ").strip() or "activity_ranking.csv"
            rows = self.analytics.get_activity_ranking(7)
            fields = [("player_name", "玩家名称"), ("battle_count", "近7日对局次数")]
        else:
            path = input("请输入导出文件名（默认 win_rate.csv）: ").strip() or "win_rate.csv"
            rows = []
            for player in self.players.list_players():
                rate = self.analytics.get_win_rate(player.player_id)
                rows.append((player.name, f"{rate:.4f}"))
            fields = [("player_name", "玩家名称"), ("win_rate", "总胜率(0-1)")]
        self.analytics.export_csv(path, fields, rows)
        print(f"分析结果已导出至 {path}")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            print("\n----- 系统配置 -----")
            print("1. 管理玩家")
            print("2. 切换棋盘显示风格")
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            choice = ask_choice("请选择功能编号: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all()

    def _manage_players(self):
        print("1. 创建玩家  2. 删除玩家  3. 查看玩家  0. 返回")
        choice = ask_choice("请选择: ", ("0", "1", "2", "3"))
        if choice == "1":
            name = input("请输入玩家名称（1-20字符）: ")
            player = self.players.create_player(name)
            if player is None:
                print("创建失败：名称为空、过长或已存在。")
            else:
                print(f"玩家创建成功，ID: {player.player_id}")
        elif choice == "2":
            players = self.players.list_players()
            if not players:
                print("暂无玩家。")
                return
            self._print_players(players)
            index = ask_int("请选择要删除的玩家编号: ", 1, len(players))
            if self.players.delete_player(players[index - 1].player_id):
                print("玩家已删除。")
            else:
                print("删除失败。")
        elif choice == "3":
            players = self.players.list_players()
            if not players:
                print("暂无玩家。")
            for player in players:
                print(f"  ID={player.player_id}  名称={player.name}  创建时间={fmt_time(player.created_at)}")

    def _switch_style(self):
        current = STYLE_NAMES.get(self.config.get_display_style(), "标准")
        print(f"当前显示风格: {current}")
        print("1. 紧凑  2. 标准  3. 展开  0. 返回")
        choice = ask_choice("请选择: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        style = DISPLAY_STYLES[int(choice) - 1]
        self.config.set_display_style(style)
        print(f"显示风格已切换为: {STYLE_NAMES[style]}")

    def _clear_all(self):
        print("警告：此操作将清空所有玩家与对局数据，并恢复默认配置。")
        confirm = input("请输入 YES 确认清空: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("所有数据已清空，系统已恢复默认状态。")


def main():
    app = BoardGameApp(DEFAULT_DB_PATH)
    app.run()


if __name__ == "__main__":
    main()
