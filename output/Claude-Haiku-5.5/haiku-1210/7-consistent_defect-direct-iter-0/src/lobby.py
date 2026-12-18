"""Command-line lobby: main menu and every user-facing flow of the system."""

import os
import time

from data.analytics import AnalyticsCenter, render_heatmap
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

MAIN_MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class ExitRequested(Exception):
    """Raised when standard input is closed so that the lobby shuts down cleanly."""


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class Lobby:
    """Main menu controller that wires together players, battles, history and analysis."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ------------------------------------------------------------------ input
    def _input(self, prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise ExitRequested()

    def _read_choice(self, prompt, low, high):
        while True:
            text = self._input(prompt)
            if text.isdigit() and low <= int(text) <= high:
                return int(text)
            print(f"输入无效，请输入 {low} 到 {high} 之间的数字。")

    # ------------------------------------------------------------------ main loop
    def run(self):
        try:
            self._report_unfinished()
            while True:
                self._print_main_menu()
                choice = self._read_choice("请选择功能 [1-5]: ", 1, 5)
                if choice == 1:
                    self.new_battle_menu()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_menu()
                else:
                    break
        except ExitRequested:
            pass
        finally:
            self.config.mark_exit()
            self.config.save()
        print("系统已退出，再见！")

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成对局（可能由于上次异常退出或未正常结束），"
                  "可通过【继续对局】进行数据恢复。")

    @staticmethod
    def _print_main_menu():
        print("\n" + "=" * 36)
        print("      棋类对战与数据统计系统")
        print("=" * 36)
        for index, item in enumerate(MAIN_MENU_ITEMS, start=1):
            print(f" {index}. {item}")
        print("=" * 36)

    # ------------------------------------------------------------------ new battle / settings
    def new_battle_menu(self):
        while True:
            print("\n--- 开始新对局 / 系统配置 ---")
            print(" 1. 五子棋 (Gomoku)")
            print(" 2. 中国象棋 (Xiangqi)")
            print(" 3. 玩家管理")
            print(" 4. 棋盘显示设置")
            print(" 5. 清空系统数据")
            print(" 0. 返回主菜单")
            choice = self._read_choice("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._start_battle("gomoku")
            elif choice == 2:
                self._start_battle("xiangqi")
            elif choice == 3:
                self.manage_players()
            elif choice == 4:
                self.board_style_menu()
            else:
                self.clear_all_data()

    def _start_battle(self, game_type):
        player1 = self._select_player("请选择玩家一（五子棋执黑 / 象棋执红）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        if game_type == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.run()
        self._report_result(game)

    def _report_result(self, game):
        if game.finished:
            if game.winner is None:
                print("对局结束：和棋。")
            else:
                print(f"对局结束，胜者：{game.winner.name}")
        else:
            print("对局已暂停并保存，可在【继续对局】中恢复。")

    def _select_player(self, title, exclude_id=None):
        while True:
            print(f"\n{title}")
            players = self.players.list_players()
            if players:
                for player in players:
                    print(f"  [{player.player_id}] {player.name}")
            else:
                print("  （暂无玩家，请先创建）")
            print("  输入玩家ID选择；输入 n 新建玩家；输入 0 取消")
            text = self._input("> ").lower()
            if text == "0":
                return None
            if text == "n":
                player = self._create_player_interactive()
                if player is None:
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    continue
                return player
            if text.isdigit():
                player = self.players.get_player(int(text))
                if player is None:
                    print("该玩家ID不存在，请重新选择。")
                    continue
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请输入玩家ID、n 或 0。")

    def _create_player_interactive(self):
        name = self._input("请输入新玩家名称（1-20 个字符）: ")
        player = self.players.create_player(name)
        if player is None:
            print("玩家名称无效（不能为空，且不超过20个字符）。")
        else:
            print(f"玩家创建成功，ID={player.player_id}，名称={player.name}")
        return player

    def manage_players(self):
        while True:
            print("\n--- 玩家管理 ---")
            print(" 1. 查看玩家列表")
            print(" 2. 创建玩家")
            print(" 3. 删除玩家")
            print(" 0. 返回")
            choice = self._read_choice("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for player in players:
                    print(f"  ID={player.player_id}  名称={player.name}")
            elif choice == 2:
                self._create_player_interactive()
            else:
                text = self._input("请输入要删除的玩家ID（0取消）: ")
                if not text.isdigit() or int(text) == 0:
                    continue
                if self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在，或该玩家有未完成的对局。")

    def board_style_menu(self):
        current = self.config.get_board_style()
        print(f"\n当前棋盘显示模式：{STYLE_NAMES.get(current, current)}")
        print(" 1. 紧凑 (compact)")
        print(" 2. 标准 (standard)")
        print(" 3. 扩展 (expanded)")
        print(" 0. 返回")
        choice = self._read_choice("请选择: ", 0, 3)
        if choice == 0:
            return
        style = BOARD_STYLES[choice - 1]
        self.config.set_board_style(style)
        print(f"棋盘显示模式已切换为：{STYLE_NAMES[style]}")

    def clear_all_data(self):
        print("警告：此操作将清空所有玩家、对局记录，并恢复默认系统设置，且不可恢复。")
        if self._input("输入 YES 确认清空: ") != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("系统数据已清空，已恢复默认状态。")

    # ------------------------------------------------------------------ continue battle
    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        print("\n--- 未完成对局 ---")
        self._print_game_table(unfinished)
        text = self._input("请输入要恢复的对局ID（0返回）: ")
        if not text.isdigit() or int(text) == 0:
            return
        row = next((g for g in unfinished if g["game_id"] == int(text)), None)
        if row is None:
            print("未找到该未完成对局。")
            return
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局中的玩家已被删除，无法恢复。")
            return
        if row["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        restored = game.restore(row["game_id"], row["move_sequence"], row["start_time"])
        print(f"数据恢复完成，已重放 {restored} 手棋。")
        game.run()
        self._report_result(game)

    # ------------------------------------------------------------------ history
    def _print_game_table(self, games):
        header = (f"{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<17} "
                  f"{'结束时间':<17} {'步数':>5} {'胜者':<12} {'状态':<10}")
        print(header)
        print("-" * len(header))
        for g in games:
            winner = self.db.get_player_name(g["winner_id"]) if g["winner_id"] is not None else "-"
            status = "已结束" if g["status"] == "finished" else "进行中"
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{self.db.get_player_name(g['player1_id']):<12} "
                  f"{self.db.get_player_name(g['player2_id']):<12} "
                  f"{format_time(g['start_time']):<17} {format_time(g['end_time']):<17} "
                  f"{g['total_moves']:>5} {winner:<12} {status:<10}")

    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n--- 历史对局记录 ---")
        self._print_game_table(games)
        text = self._input("输入对局ID查看走法序列（0返回）: ")
        if not text.isdigit() or int(text) == 0:
            return
        game = self.db.get_game(int(text))
        if game is None:
            print("未找到该对局。")
            return
        print(f"对局 {game['game_id']} 走法序列：{game['move_sequence'] or '（无）'}")

    # ------------------------------------------------------------------ analysis center
    def analysis_menu(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print(" 1. 近7日对局频次排名")
            print(" 2. 胜率统计")
            print(" 3. 开局热力图与高频走法序列")
            print(" 4. 导出分析结果 (CSV)")
            print(" 0. 返回主菜单")
            choice = self._read_choice("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_analysis()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        print("\n--- 近7日对局频次排名 ---")
        print(f"{'排名':>4}  {'玩家':<14} {'对局次数':>8}")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"{index:>4}  {name:<14} {count:>8}")

    def _show_win_rates(self):
        summary = self.analytics.get_win_rate_summary()
        print("\n--- 胜率概览 ---")
        print(f"{'玩家':<14} {'场次':>5} {'总胜率':>8} {'五子棋':>8} {'象棋':>8} {'近7日':>8} {'近30日':>8}")
        for row in summary:
            print(f"{row['player_name']:<14} {row['games_total']:>5} {row['overall']:>8.2%} "
                  f"{row['gomoku']:>8.2%} {row['xiangqi']:>8.2%} {row['weekly']:>8.2%} "
                  f"{row['monthly']:>8.2%}")
        players = self.players.list_players()
        if not players:
            return
        text = self._input("输入玩家ID查看详细胜率（0返回）: ")
        if not text.isdigit() or int(text) == 0:
            return
        pid = int(text)
        if self.players.get_player(pid) is None:
            print("玩家不存在。")
            return
        print("游戏类型: 0-全部 1-五子棋 2-象棋")
        gtype_choice = self._read_choice("请选择: ", 0, 2)
        game_type = {0: None, 1: "gomoku", 2: "xiangqi"}[gtype_choice]
        print("统计周期: 0-全部 1-近7日(周) 2-近30日(月)")
        period_choice = self._read_choice("请选择: ", 0, 2)
        period = {0: None, 1: "weekly", 2: "monthly"}[period_choice]
        print("对手水平: 0-不限 1-高 2-中 3-低")
        level_choice = self._read_choice("请选择: ", 0, 3)
        level = {0: None, 1: "high", 2: "medium", 3: "low"}[level_choice]
        rate = self.analytics.get_win_rate(pid, game_type, period, level)
        print(f"玩家 {self.db.get_player_name(pid)} 的胜率：{rate:.2%}")

    def _show_heatmap(self):
        print("选择游戏类型: 1-五子棋 2-中国象棋")
        choice = self._read_choice("请选择: ", 1, 2)
        game_type = "gomoku" if choice == 1 else "xiangqi"
        grid = self.analytics.get_move_heatmap(game_type)
        if game_type == "gomoku":
            row_labels = [str(i + 1) for i in range(len(grid))]
            col_labels = [chr(65 + i) for i in range(len(grid[0]))]
        else:
            row_labels = [str(i) for i in range(len(grid))]
            col_labels = [chr(97 + i) for i in range(len(grid[0]))]
        print(f"\n--- {GAME_NAMES[game_type]} 开局热力图（每格为落子/目标次数）---")
        print(render_heatmap(grid, row_labels, col_labels))
        for length in (2, 3):
            patterns = self.analytics.mine_frequent_sequences(game_type, length=length, min_support=2, top_n=10)
            print(f"\n高频走法序列（长度 {length}，支持度≥2 局）：")
            if not patterns:
                print("  （暂无满足条件的序列）")
            for pattern, support in patterns:
                print(f"  {' -> '.join(pattern):<24} 出现于 {support} 局")

    def _export_analysis(self):
        default_path = os.path.join(self.config.data_dir, "analysis_export.csv")
        path = self._input(f"请输入导出文件路径（回车使用 {default_path}）: ") or default_path
        print("选择热力图/序列统计的游戏类型: 1-五子棋 2-中国象棋")
        choice = self._read_choice("请选择: ", 1, 2)
        game_type = "gomoku" if choice == 1 else "xiangqi"
        try:
            output = self.analytics.export_csv(path, days=7, game_type=game_type)
            print(f"分析结果已导出至：{output}")
        except OSError as exc:
            print(f"导出失败：{exc}")
