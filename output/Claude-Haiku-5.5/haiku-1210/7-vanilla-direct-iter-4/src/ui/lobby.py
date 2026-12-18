"""Main menu, configuration, history and analysis screens."""
import os

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, PROJECT_ROOT, ConfigManager

STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
DEFAULT_REPORT_PATH = os.path.join(PROJECT_ROOT, "data", "analysis_report.csv")


class App:
    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- input helpers -----
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _confirm(self, prompt):
        return self._ask(prompt + " (y/n): ").lower() in ("y", "yes", "是")

    def _print_players(self, players):
        if not players:
            print("  暂无玩家。")
            return
        for player in players:
            print(f"  ID {player.player_id}: {player.name}")

    def _choose_player(self, prompt, players, exclude=None):
        while True:
            raw = self._ask(prompt)
            if raw == "":
                return None
            if not raw.isdigit():
                print("输入错误：请输入玩家ID（数字）。")
                continue
            pid = int(raw)
            match = next((p for p in players if p.player_id == pid), None)
            if match is None:
                print("该玩家ID不存在，请重新输入。")
                continue
            if exclude is not None and match.player_id == exclude.player_id:
                print("不能选择同一名玩家，请重新输入。")
                continue
            return match

    def _choose_game_type(self, allow_all=False):
        options = {"1": "gomoku", "2": "xiangqi"}
        print("  1. 五子棋  2. 中国象棋" + ("  0. 全部" if allow_all else ""))
        while True:
            choice = self._ask("请选择对局类型: ")
            if allow_all and choice == "0":
                return None
            if choice in options:
                return options[choice]
            print("输入错误：请输入有效编号。")

    # ----- main loop -----
    def _print_main_menu(self):
        print()
        print("=" * 40)
        print("          棋类对战与数据统计系统")
        print("=" * 40)
        print("  1. 开始新对局")
        print("  2. 继续对局")
        print("  3. 查看历史数据")
        print("  4. 数据分析中心")
        print("  5. 退出系统")
        if self.config.get_unfinished_battle():
            print("  [提示] 存在未完成的对局，可选择“继续对局”恢复。")

    def run(self):
        try:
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
                    if self._confirm("确定要退出系统吗?"):
                        print("感谢使用，再见！")
                        break
                else:
                    print("输入错误：请输入 1-5 之间的数字。")
        finally:
            self.db.close()

    # ----- battles -----
    def start_new_battle(self):
        while True:
            print("--- 开始新对局 ---")
            print("  1. 五子棋")
            print("  2. 中国象棋")
            print("  3. 玩家管理")
            print("  4. 显示样式设置")
            print("  5. 清空系统数据")
            print("  0. 返回主菜单")
            choice = self._ask("请输入选项: ")
            if choice == "1":
                self._launch_game("gomoku")
                return
            if choice == "2":
                self._launch_game("xiangqi")
                return
            if choice == "3":
                self.player_menu()
            elif choice == "4":
                self.style_menu()
            elif choice == "5":
                self.clear_all_data()
            elif choice == "0":
                return
            else:
                print("输入错误：请输入有效编号。")

    def _launch_game(self, game_type):
        players = self.player_manager.list_players()
        if len(players) < 2:
            print("至少需要 2 名玩家，请先在“玩家管理”中创建。")
            return
        pending = self.config.get_unfinished_battle()
        if pending:
            if not self._confirm("检测到未完成对局，开始新对局将放弃该对局记录，是否继续?"):
                return
            if pending.get("game_id") is not None:
                self.db.abandon_game(pending["game_id"])
            self.config.set_unfinished_battle(None)
        print("可用玩家:")
        self._print_players(players)
        player1 = self._choose_player("请选择先手/红方玩家ID (回车取消): ", players)
        if player1 is None:
            return
        player2 = self._choose_player("请选择后手/黑方玩家ID (回车取消): ", players, exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.run()

    def continue_battle(self):
        row = None
        pending = self.config.get_unfinished_battle()
        if pending and pending.get("game_id") is not None:
            candidate = self.db.get_game(pending["game_id"])
            if candidate is not None and candidate["status"] == "ongoing":
                row = candidate
        if row is None:
            unfinished = self.db.get_unfinished_games()
            if unfinished:
                row = unfinished[0]
        if row is None:
            print("没有可以继续的未完成对局。")
            return
        player1 = self.player_manager.get_player(row["player1_id"])
        player2 = self.player_manager.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家已被删除，无法恢复该对局。")
            self.db.abandon_game(row["game_id"])
            self.config.set_unfinished_battle(None)
            return
        game_class = GAME_CLASSES.get(row["game_type"])
        if game_class is None:
            print("未知的对局类型，无法恢复。")
            return
        print(f"正在恢复 {GAME_LABELS[row['game_type']]} 对局 (ID {row['game_id']})...")
        game = game_class(player1, player2, self.db, self.config)
        game.run(resume_game_id=row["game_id"])

    # ----- configuration -----
    def player_menu(self):
        while True:
            print("--- 玩家管理 (最多 10 名) ---")
            self._print_players(self.player_manager.list_players())
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = self._ask("请输入选项: ")
            if choice == "1":
                if self.player_manager.count_players() >= 10:
                    print("玩家数量已达上限(10)，请先删除部分玩家。")
                    continue
                name = self._ask("请输入玩家名称 (1-12 字符): ")
                player = self.player_manager.create_player(name)
                if player:
                    print(f"创建成功，玩家ID为 {player.player_id}。")
                else:
                    print("创建失败：名称为空、过长或已存在。")
            elif choice == "2":
                raw = self._ask("请输入要删除的玩家ID: ")
                if not raw.isdigit():
                    print("输入错误：请输入数字ID。")
                    continue
                pid = int(raw)
                if not self._confirm("删除玩家将同时删除其相关对局记录，确认删除吗?"):
                    continue
                if self.player_manager.delete_player(pid):
                    pending = self.config.get_unfinished_battle()
                    if pending and pending.get("player1_id") is not None and \
                            pid in (pending.get("player1_id"), pending.get("player2_id")):
                        self.config.set_unfinished_battle(None)
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家ID不存在。")
            elif choice == "0":
                return
            else:
                print("输入错误：请输入有效编号。")

    def style_menu(self):
        current = self.config.get_board_style()
        print(f"当前显示样式: {STYLE_NAMES.get(current, current)}")
        print("  1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._ask("请选择样式: ")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice in mapping:
            style = mapping[choice]
            if style in BOARD_STYLES and self.config.set_board_style(style):
                print(f"显示样式已切换为: {STYLE_NAMES[style]}")
            else:
                print("设置失败，请稍后重试。")
        elif choice != "0":
            print("输入错误：请输入有效编号。")

    def clear_all_data(self):
        print("警告: 此操作将删除所有玩家、对局记录与配置，恢复为默认状态。")
        if self._ask("请输入 YES 确认清空: ") != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("系统数据已清空，已恢复默认状态。")

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        print(f"{'ID':<5}{'类型':<10}{'玩家1':<14}{'玩家2':<14}{'开始时间':<20}"
              f"{'手数':<6}{'状态':<11}{'结果':<8}{'胜者'}")
        for g in games:
            start = _format_time(g["start_time"])
            winner = names.get(g["winner_id"], "-") if g["winner_id"] else "-"
            print(f"{g['game_id']:<5}{GAME_LABELS.get(g['game_type'], g['game_type']):<10}"
                  f"{names.get(g['player1_id'], '?'):<14}{names.get(g['player2_id'], '?'):<14}"
                  f"{start:<20}{g['total_moves']:<6}{g['status']:<11}"
                  f"{(g['result'] or '-'):<8}{winner}")
        raw = self._ask("输入对局ID查看走法详情 (回车返回): ")
        if raw.isdigit():
            game = self.db.get_game(int(raw))
            if game is None:
                print("未找到该对局。")
            else:
                print(f"对局 {game['game_id']} 走法序列 ({game['total_moves']} 手):")
                print(game["move_sequence"] or "(无)")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("--- 数据分析中心 ---")
            print("  1. 玩家活跃度排名 (滑动窗口)")
            print("  2. 胜率统计")
            print("  3. 开局热力图与高频走法序列")
            print("  4. 导出分析结果 (CSV)")
            print("  0. 返回主菜单")
            choice = self._ask("请输入选项: ")
            if choice == "1":
                self._activity_menu()
            elif choice == "2":
                self._win_rate_menu()
            elif choice == "3":
                self._opening_menu()
            elif choice == "4":
                self._export_menu()
            elif choice == "0":
                return
            else:
                print("输入错误：请输入有效编号。")

    def _activity_menu(self):
        raw = self._ask("统计最近多少天 (默认 7): ")
        days = int(raw) if raw.isdigit() and int(raw) > 0 else 7
        ranking = self.analytics.get_activity_ranking(days)
        print(f"最近 {days} 天对局频次排名:")
        if not ranking:
            print("  暂无数据。")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name}: {count} 局")

    def _win_rate_menu(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        self._print_players(players)
        player = self._choose_player("请输入要统计的玩家ID: ", players)
        if player is None:
            return
        game_type = self._choose_game_type(allow_all=True)
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"总胜率: {overall * 100:.1f}%")
        for period, label in (("weekly", "周"), ("monthly", "月")):
            rates = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            print(f"按{label}胜率:")
            if not rates:
                print("  暂无数据。")
            for key, rate in rates.items():
                print(f"  {key}: {rate * 100:.1f}%")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        level_names = {"strong": "强者(对手胜率>=60%)", "medium": "中等(40%-60%)",
                       "weak": "弱者(<40%)"}
        print("按对手水平胜率:")
        if not levels:
            print("  暂无数据。")
        for level in ("strong", "medium", "weak"):
            if level in levels:
                print(f"  {level_names[level]}: {levels[level] * 100:.1f}%")

    def _opening_menu(self):
        game_type = self._choose_game_type()
        grid = self.analytics.get_opening_heatmap(game_type)
        print(f"{GAME_LABELS[game_type]} 开局热力图 (前 {AnalyticsCenter.OPENING_MOVES} 手):")
        print(AnalyticsCenter.render_heatmap(grid))
        print("高频走法序列 (支持度>=2):")
        sequences = self.analytics.get_frequent_sequences(game_type, length=2, min_support=2)
        if not sequences:
            print("  暂无数据。")
        for seq, support in sequences:
            print(f"  {' -> '.join(seq)}  (出现 {support} 局)")

    def _export_menu(self):
        raw = self._ask(f"导出路径 (回车默认 {DEFAULT_REPORT_PATH}): ")
        path = raw or DEFAULT_REPORT_PATH
        directory = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(directory, exist_ok=True)
            self.analytics.export_analysis_csv(path)
            print(f"分析结果已导出至: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")


def _format_time(timestamp):
    import time
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))
