"""Command-line lobby: main menu, battles, history, analysis and system configuration."""
import os
import time
from datetime import datetime

from data.analytics import MONTHLY, WEEKLY
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES

MAIN_MENU = (
    "开始新对局 (Start New Battle)",
    "继续对局 (Continue Battle)",
    "查看历史数据 (View Historical Data)",
    "数据分析中心 (Data Analysis Center)",
    "退出系统 (Exit System)",
)
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋 (Gomoku)", "xiangqi": "中国象棋 (Chinese Chess)"}
STYLE_OPTIONS = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_LABELS = {"compact": "紧凑 (compact)", "standard": "标准 (standard)", "expanded": "扩展 (expanded)"}
STATUS_LABELS = {"in_progress": "进行中", "finished": "已结束"}
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _format_time(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    def __init__(self, db_manager, player_manager, config_manager, analytics_center, export_dir):
        self.db = db_manager
        self.pm = player_manager
        self.config = config_manager
        self.analytics = analytics_center
        self.export_dir = export_dir

    # ----- main loop -----
    def run(self):
        try:
            self._show_recovery_notice()
            while True:
                self._print_main_menu()
                choice = input("请输入功能编号 (c = 系统配置): ").strip()
                if choice.lower() == "c":
                    self.system_config_menu()
                    continue
                if choice not in {"1", "2", "3", "4", "5"}:
                    print("输入无效：请输入菜单中的数字编号（1-5）。")
                    continue
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                else:
                    self._save_system_state()
                    print("系统已退出，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入中断，正在保存系统状态...")
            self._save_system_state()

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        for index, item in enumerate(MAIN_MENU, 1):
            print(f"{index}. {item}")

    def _show_recovery_notice(self):
        unfinished = self.db.get_unfinished_game()
        if unfinished:
            print(f"提示：检测到未完成的对局（编号 {unfinished['game_id']}，"
                  f"{GAME_TYPE_NAMES.get(unfinished['game_type'], unfinished['game_type'])}，"
                  f"已保存 {unfinished['total_moves']} 步），可选择“继续对局”恢复。")

    def _save_system_state(self):
        self.db.set_state("last_exit_time", str(time.time()))
        unfinished = self.db.get_unfinished_game()
        self.db.set_state("has_unfinished_battle", "1" if unfinished else "0")
        self.db.set_state("unfinished_game_id", str(unfinished["game_id"]) if unfinished else "")

    # ----- helpers -----
    def _ask_game_type(self, include_all=False):
        """Return 'gomoku', 'xiangqi', 'all' (if allowed) or None to cancel."""
        print("1. 五子棋 (Gomoku)")
        print("2. 中国象棋 (Chinese Chess)")
        print("0. 全部 (All)" if include_all else "0. 返回 (Back)")
        while True:
            choice = input("请选择游戏类型: ").strip()
            if choice == "1":
                return "gomoku"
            if choice == "2":
                return "xiangqi"
            if choice == "0":
                return "all" if include_all else None
            print("输入无效：请输入 0、1 或 2。")

    def _select_player(self, players, prompt):
        for index, player in enumerate(players, 1):
            print(f"{index}. {player.name} ({player.player_id})")
        while True:
            choice = input(f"{prompt}（输入序号，0 返回）: ").strip()
            if choice == "0":
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                return players[int(choice) - 1]
            print("输入无效：请输入列表中的序号。")

    def _run_game(self, game):
        result = game.run()
        if result != "finished":
            print("对局已暂停，进度已保存（可通过“继续对局”恢复）。")

    # ----- battles -----
    def start_new_battle(self):
        game_type = self._ask_game_type()
        if game_type is None:
            return
        players = self.pm.list_players()
        if len(players) < 2:
            print("至少需要两名玩家，请先在系统配置中创建玩家。")
            return
        print("请选择玩家1（先手，象棋为红方）:")
        player1 = self._select_player(players, "玩家1")
        if player1 is None:
            return
        print("请选择玩家2:")
        player2 = self._select_player([p for p in players if p.player_id != player1.player_id], "玩家2")
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        row = self.db.get_unfinished_game()
        if row is None:
            print("没有未完成的对局。")
            return
        player1 = self.pm.get_player(row["player1_id"])
        player2 = self.pm.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("该对局的玩家信息已被删除，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.attach(row["game_id"], row["move_sequence"].split(), row["start_time"])
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print(f"已恢复对局 {row['game_id']}，共 {len(game.move_notations)} 步。")
        self._run_game(game)

    # ----- history -----
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.pm.list_players()}
        header = (f"{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<19} "
                  f"{'结束时间':<19} {'步数':>4} {'结果':<12} 状态")
        print(header)
        print("-" * len(header))
        for g in games:
            if g["winner_id"]:
                result = names.get(g["winner_id"], g["winner_id"]) + " 胜"
            elif g["status"] == "finished":
                result = "平局"
            else:
                result = "-"
            print(f"{g['game_id']:>4} {GAME_TYPE_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{names.get(g['player1_id'], g['player1_id']):<12} "
                  f"{names.get(g['player2_id'], g['player2_id']):<12} "
                  f"{_format_time(g['start_time']):<19} {_format_time(g['end_time']):<19} "
                  f"{g['total_moves']:>4} {result:<12} {STATUS_LABELS.get(g['status'], g['status'])}")
        choice = input("输入对局编号查看关键走法序列（回车返回）: ").strip()
        if choice.isdigit():
            game = next((g for g in games if g["game_id"] == int(choice)), None)
            if game is None:
                print("未找到该对局。")
            else:
                print("走法序列：", game["move_sequence"] or "（无）")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 (Data Analysis Center) -----")
            print("1. 近7天对局频次排行 (7-day battle frequency ranking)")
            print("2. 胜率统计 (Win rate statistics)")
            print("3. 开局热力图与高频走法序列 (Opening heatmap & sequences)")
            print("4. 导出分析结果 CSV (Export CSV)")
            print("0. 返回主菜单 (Back)")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入无效：请输入菜单中的编号。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        print(f"{'排名':>4}  {'玩家':<14} 近7天对局数")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4}  {name:<14} {count}")

    def _show_win_rate(self):
        players = self.pm.list_players()
        if not players:
            print("暂无玩家。")
            return
        player = self._select_player(players, "选择玩家")
        if player is None:
            return
        game_type = self._ask_game_type(include_all=True)
        if game_type is None:
            return
        game_filter = None if game_type == "all" else game_type
        print("统计周期: 1. 周 (weekly)  2. 月 (monthly)")
        period = WEEKLY if input("请选择: ").strip() != "2" else MONTHLY
        print(f"总胜率: {self.analytics.get_win_rate(player.player_id, game_filter):.2%}")
        print(f"按{'周' if period == WEEKLY else '月'}统计:")
        for key, rate in self.analytics.get_win_rate_by_period(player.player_id, game_filter, period).items():
            print(f"  {key}: {rate:.2%}")
        print("按对手等级统计（novice <5局, intermediate <20局, expert >=20局）:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_filter).items():
            print(f"  {level}: {rate:.2%}")

    def _show_opening_analysis(self):
        game_type = self._ask_game_type()
        if game_type is None:
            return
        print(self.analytics.build_opening_heatmap(game_type))
        patterns = self.analytics.mine_opening_sequences(game_type)[:10]
        if not patterns:
            print("没有满足支持度阈值的高频开局序列。")
            return
        print("高频开局序列（序列, 支持度）:")
        for seq, support in patterns:
            print(f"  {seq}  ->  {support}")

    def _export_csv(self):
        default = os.path.join(self.export_dir, f"analysis_{datetime.now():%Y%m%d_%H%M%S}.csv")
        path = input(f"导出路径（回车使用 {default}）: ").strip() or default
        try:
            written = self.analytics.export_analysis_csv(path)
            print(f"分析结果已导出: {written}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ----- system configuration -----
    def system_config_menu(self):
        while True:
            print("\n----- 系统配置 (System Configuration) -----")
            print("1. 创建玩家 (Create player)")
            print("2. 删除玩家 (Delete player)")
            print("3. 查看玩家列表 (List players)")
            print("4. 切换棋盘显示风格 (Board display style)")
            print("5. 清空所有系统数据 (Clear all data)")
            print("0. 返回主菜单 (Back)")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._create_player()
            elif choice == "2":
                self._delete_player()
            elif choice == "3":
                self._list_players()
            elif choice == "4":
                self._switch_style()
            elif choice == "5":
                self._clear_all_data()
            else:
                print("输入无效：请输入菜单中的编号。")

    def _create_player(self):
        name = input("请输入玩家名称（最多12个字符）: ")
        player = self.pm.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长、重复，或已达到玩家数量上限。")
        else:
            print(f"玩家创建成功：{player.name} ({player.player_id})")

    def _delete_player(self):
        players = self.pm.list_players()
        if not players:
            print("暂无玩家。")
            return
        player = self._select_player(players, "选择要删除的玩家")
        if player is None:
            return
        if self.pm.delete_player(player.player_id):
            print(f"已删除玩家：{player.name}（历史对局记录保留）")
        else:
            print("删除失败。")

    def _list_players(self):
        players = self.pm.list_players()
        if not players:
            print("暂无玩家。")
            return
        for index, player in enumerate(players, 1):
            print(f"{index}. {player.name} ({player.player_id})")

    def _switch_style(self):
        print(f"当前显示风格: {STYLE_LABELS.get(self.config.display_style, self.config.display_style)}")
        for key, style in STYLE_OPTIONS.items():
            print(f"{key}. {STYLE_LABELS[style]}")
        print("0. 取消")
        choice = input("请选择: ").strip()
        if choice == "0":
            return
        style = STYLE_OPTIONS.get(choice)
        if style in DISPLAY_STYLES and self.config.set_display_style(style):
            print(f"已切换为 {STYLE_LABELS[style]}")
        else:
            print("输入无效或保存失败。")

    def _clear_all_data(self):
        confirm = input("该操作将删除所有对局、玩家与日志数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("所有系统数据已清空，系统已恢复默认状态。")
