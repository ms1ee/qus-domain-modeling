"""Command line lobby, configuration and analysis menus."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLES

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "battle.db")

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋 (Gomoku)", "xiangqi": "中国象棋 (Chinese Chess)"}
STYLE_NAMES = {
    "compact": "紧凑 (compact)",
    "standard": "标准 (standard)",
    "expanded": "扩展 (expanded)",
}


def _fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(timestamp)))


class App:
    """Main application: lobby menu, battle setup, history and analysis."""

    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=None):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        try:
            self._report_unfinished()
            while True:
                self._print_main_menu()
                choice = self._read_choice("请输入功能编号: ", ("1", "2", "3", "4", "5"))
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    print("感谢使用，再见!")
                    break
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，系统已退出。")
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 个未完成对局，可通过“继续对局”恢复。")

    # ------------------------------------------------------------------ #
    # Input helpers
    # ------------------------------------------------------------------ #
    def _read_choice(self, prompt, valid):
        while True:
            value = input(prompt).strip()
            if value in valid:
                return value
            print("输入无效，请输入菜单中的数字编号。")

    def _read_int(self, prompt, default=None, minimum=1):
        while True:
            value = input(prompt).strip()
            if value == "" and default is not None:
                return default
            try:
                number = int(value)
                if number >= minimum:
                    return number
            except ValueError:
                pass
            print("输入无效，请输入合法的整数。")

    def _read_float(self, prompt, default):
        while True:
            value = input(prompt).strip()
            if value == "":
                return default
            try:
                number = float(value)
                if 0 < number <= 1:
                    return number
            except ValueError:
                pass
            print("输入无效，请输入 0 到 1 之间的小数。")

    def _name_map(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    # ------------------------------------------------------------------ #
    # Battle setup
    # ------------------------------------------------------------------ #
    def start_new_battle(self):
        print("\n--- 选择游戏 ---")
        print("1. 五子棋 (Gomoku)")
        print("2. 中国象棋 (Chinese Chess)")
        print("0. 返回")
        choice = self._read_choice("请选择: ", ("0", "1", "2"))
        if choice == "0":
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("选择玩家1 (五子棋黑棋 / 象棋红方先手)")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家2", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.run()
        self._print_outcome(game)

    def _print_outcome(self, game):
        if game.finished:
            if game.winner is not None:
                print(f"对局结束，胜者: {game.winner.name}")
            else:
                print("对局结束，和棋。")
        else:
            print("对局已暂停，可通过“继续对局”恢复。")

    def _select_player(self, title, exclude_id=None):
        show_all = False
        while True:
            if show_all:
                players = self.players.list_players()
            else:
                players = self.players.get_recent_profiles(
                    self.config.get_max_player_profiles()
                )
            players = [p for p in players if p.player_id != exclude_id]
            total = len(self.players.list_players())
            print(f"\n--- {title} ---")
            if not players:
                print("  (暂无玩家档案)")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} [{player.player_id}]")
            scope = "全部" if show_all else "最近"
            print(f"  N. 新建玩家  D. 删除玩家  A. 切换显示范围(当前{scope}, 共{total}个)")
            print("  S. 系统设置  B. 返回")
            raw = input("请选择玩家编号或操作: ").strip()
            key = raw.upper()
            if key.isdigit():
                index = int(key)
                if 1 <= index <= len(players):
                    return players[index - 1]
                print("输入无效，请输入列表中的编号。")
            elif key == "B":
                return None
            elif key == "N":
                name = input("请输入新玩家名称(1-20个字符): ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家名称无效，请输入1-20个字符。")
                else:
                    print(f"已创建玩家: {player.name} [{player.player_id}]")
                    if player.player_id != exclude_id:
                        return player
            elif key == "D":
                self._delete_player_flow()
            elif key == "A":
                show_all = not show_all
            elif key == "S":
                self.settings_menu()
            else:
                print("输入无效，请重新选择。")

    def _delete_player_flow(self):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家档案。")
            return
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name} [{player.player_id}]")
        raw = input("请输入要删除的玩家编号或玩家ID (回车取消): ").strip()
        if not raw:
            return
        target = None
        if raw.isdigit() and 1 <= int(raw) <= len(players):
            target = players[int(raw) - 1]
        else:
            target = self.players.get_player(raw.upper()) or self.players.get_player(raw)
        if target is None:
            print("未找到该玩家。")
            return
        confirm = input(f"确认删除玩家 {target.name}? (y/N): ").strip().lower()
        if confirm == "y":
            self.players.delete_player(target.player_id)
            print("玩家已删除。")
        else:
            print("已取消删除。")

    # ------------------------------------------------------------------ #
    # Continue battle
    # ------------------------------------------------------------------ #
    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("当前没有未完成的对局。")
            return
        names = self._name_map()
        print("\n--- 未完成对局 ---")
        for index, row in enumerate(unfinished, 1):
            moves = len(self.db.get_moves(row["game_id"]))
            print(
                f"  {index}. [{row['game_id']}] {GAME_NAMES.get(row['game_type'], row['game_type'])} "
                f"{names.get(row['player1_id'], row['player1_id'])} vs "
                f"{names.get(row['player2_id'], row['player2_id'])} "
                f"开始于 {_fmt_time(row['start_time'])} 已下 {moves} 手"
            )
        print("  0. 返回")
        index = self._read_int("请选择要继续的对局编号: ", default=0, minimum=0)
        if index == 0:
            return
        if index > len(unfinished):
            print("输入无效，请输入列表中的编号。")
            return
        row = unfinished[index - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家档案已被删除，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.resume(row["game_id"], self.db.get_moves(row["game_id"]))
        except ValueError as exc:
            print(f"恢复对局失败: {exc}")
            return
        game.run()
        self._print_outcome(game)

    # ------------------------------------------------------------------ #
    # History
    # ------------------------------------------------------------------ #
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print(
            f"\n{'ID':>4} {'类型':<10} {'玩家1':<12} {'玩家2':<12} "
            f"{'开始时间':<19} {'结束时间':<19} {'步数':>5} {'结果':<10} 关键走法"
        )
        for g in games:
            if g["status"] != "finished":
                result = "进行中"
            elif g["winner_id"] is None:
                result = "和棋"
            else:
                result = "胜: " + names.get(g["winner_id"], g["winner_id"])
            print(
                f"{g['game_id']:>4} {g['game_type']:<10} "
                f"{names.get(g['player1_id'], g['player1_id']):<12} "
                f"{names.get(g['player2_id'], g['player2_id']):<12} "
                f"{_fmt_time(g['start_time']):<19} {_fmt_time(g['end_time']):<19} "
                f"{g['total_moves']:>5} {result:<10} {(g['move_sequence'] or '')[:40]}"
            )

    # ------------------------------------------------------------------ #
    # Settings
    # ------------------------------------------------------------------ #
    def settings_menu(self):
        while True:
            current = self.config.get_display_style()
            print("\n--- 系统设置 ---")
            print(f"当前棋盘样式: {STYLE_NAMES.get(current, current)}")
            print("1. 切换棋盘显示样式")
            print("2. 管理玩家档案")
            print("3. 清空所有系统数据")
            print("0. 返回")
            choice = self._read_choice("请选择: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                self._change_display_style()
            elif choice == "2":
                self._manage_players()
            else:
                self._clear_all_data()

    def _change_display_style(self):
        for index, style in enumerate(DISPLAY_STYLES, 1):
            print(f"{index}. {STYLE_NAMES[style]}")
        choice = self._read_choice("请选择样式: ", tuple(str(i) for i in range(1, len(DISPLAY_STYLES) + 1)))
        style = DISPLAY_STYLES[int(choice) - 1]
        self.config.set_display_style(style)
        print(f"棋盘样式已切换为 {STYLE_NAMES[style]}。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家档案管理 ---")
            if not players:
                print("  (暂无玩家)")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} [{player.player_id}]")
            print("C. 新建玩家  D. 删除玩家  B. 返回")
            choice = input("请选择: ").strip().upper()
            if choice == "B":
                return
            if choice == "C":
                name = input("请输入新玩家名称(1-20个字符): ")
                player = self.players.create_player(name)
                print("玩家名称无效。" if player is None else f"已创建玩家: {player.name} [{player.player_id}]")
            elif choice == "D":
                self._delete_player_flow()
            else:
                print("输入无效，请重新选择。")

    def _clear_all_data(self):
        confirm = input("此操作将删除所有对局、玩家与日志数据，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("系统数据已清空，配置已恢复默认。")

    # ------------------------------------------------------------------ #
    # Analysis center
    # ------------------------------------------------------------------ #
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7天活跃度排名 (Activity Ranking)")
            print("2. 胜率统计 (按游戏类型)")
            print("3. 胜率统计 (按时间周期)")
            print("4. 胜率统计 (按对手等级)")
            print("5. 开局热力图 (Opening Heatmap)")
            print("6. 高频走法序列 (Sequence Patterns)")
            print("7. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._read_choice("请选择分析功能: ", ("0", "1", "2", "3", "4", "5", "6", "7"))
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_win_rate_by_period()
            elif choice == "4":
                self._show_win_rate_by_level()
            elif choice == "5":
                self._show_heatmap()
            elif choice == "6":
                self._show_sequences()
            else:
                self._export_csv()

    def _show_ranking(self):
        days = self._read_int("统计窗口天数 (默认7): ", default=7)
        ranking = self.analytics.get_activity_ranking(days)
        print(f"\n近 {days} 天对局频率排名")
        if not ranking:
            print("  (窗口内无对局)")
            return
        print(f"{'排名':>4}  {'玩家':<16} 场次")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4}  {name:<16} {count}")

    def _pick_existing_player(self, title):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return None
        print(f"\n--- {title} ---")
        for index, player in enumerate(players, 1):
            print(f"  {index}. {player.name} [{player.player_id}]")
        index = self._read_int("请选择玩家编号: ", minimum=1)
        if index > len(players):
            print("输入无效。")
            return None
        return players[index - 1]

    def _read_game_filter(self):
        print("游戏类型: 0. 全部  1. 五子棋  2. 中国象棋")
        choice = self._read_choice("请选择: ", ("0", "1", "2"))
        return {"0": None, "1": "gomoku", "2": "xiangqi"}[choice]

    def _show_win_rate(self):
        player = self._pick_existing_player("选择玩家")
        if player is None:
            return
        game_type = self._read_game_filter()
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 胜率: {rate:.2%}")

    def _show_win_rate_by_period(self):
        player = self._pick_existing_player("选择玩家")
        if player is None:
            return
        print("周期: 1. 每周  2. 每月")
        period = "weekly" if self._read_choice("请选择: ", ("1", "2")) == "1" else "monthly"
        game_type = self._read_game_filter()
        stats = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
        print(f"\n{player.name} 按{'周' if period == 'weekly' else '月'}胜率统计")
        if not stats:
            print("  (无数据)")
        for key, (games, rate) in stats.items():
            print(f"  {key}: 场次 {games}, 胜率 {rate:.2%}")

    def _show_win_rate_by_level(self):
        player = self._pick_existing_player("选择玩家")
        if player is None:
            return
        game_type = self._read_game_filter()
        stats = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        print(f"\n{player.name} 按对手等级胜率统计")
        if not stats:
            print("  (无数据)")
        for level, (games, rate) in stats.items():
            print(f"  对手等级 {level}: 场次 {games}, 胜率 {rate:.2%}")

    def _show_heatmap(self):
        print("游戏类型: 1. 五子棋  2. 中国象棋")
        game_type = "gomoku" if self._read_choice("请选择: ", ("1", "2")) == "1" else "xiangqi"
        heatmap = self.analytics.get_opening_heatmap(game_type)
        print()
        print(heatmap["asciiRendering"])

    def _show_sequences(self):
        print("游戏类型: 1. 五子棋  2. 中国象棋")
        game_type = "gomoku" if self._read_choice("请选择: ", ("1", "2")) == "1" else "xiangqi"
        min_support = self._read_float("最小支持度 0-1 (默认0.3): ", 0.3)
        patterns = self.analytics.get_frequent_move_sequences(game_type, min_support=min_support)
        print("\n高频走法序列 (前10手内, 按支持度排序)")
        if not patterns:
            print("  (无满足条件的序列)")
        for pattern in patterns:
            print(f"  {pattern['sequence']}  支持次数={pattern['support']}  支持度={pattern['minSupport']:.2%}")

    def _export_csv(self):
        path = input("导出文件路径 (默认 analysis_report.csv): ").strip() or "analysis_report.csv"
        days = self._read_int("活跃度统计窗口天数 (默认7): ", default=7)
        written = self.analytics.export_csv(path, days)
        print(f"分析结果已导出至: {written}")
