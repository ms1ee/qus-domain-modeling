"""Command-line lobby: main menu, battle flow, history, analysis and system configuration."""

import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

DEFAULT_DB_PATH = "boardgame.db"
ACTIVITY_WINDOW_DAYS = 7
EXPORT_DEFAULT_PATH = "analysis_export.csv"
MAIN_MENU_OPTIONS = (
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
)
MAIN_MENU_LABELS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
STATUS_LABELS = {"inProgress": "进行中", "finished": "已结束", "abandoned": "已放弃"}


def fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class MainMenu:
    def __init__(self):
        self.options = list(MAIN_MENU_OPTIONS)
        self.selected_option = 0

    def render(self):
        lines = ["", "========== 棋类对战与数据统计系统 =========="]
        for index, (english, chinese) in enumerate(zip(self.options, MAIN_MENU_LABELS), start=1):
            lines.append(f"  {index}. {english} ({chinese})")
        lines.append("  c. 系统配置 (System Configuration)")
        lines.append("=============================================")
        return "\n".join(lines)

    def parse_choice(self, text):
        text = (text or "").strip()
        if not text.isdigit():
            return None
        number = int(text)
        if 1 <= number <= len(self.options):
            self.selected_option = number - 1
            return number
        return None


class Lobby:
    def __init__(self, db_path=DEFAULT_DB_PATH, config=None):
        self.config = config if config is not None else ConfigManager()
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db, self.config)
        self.analytics = AnalyticsCenter(self.db)
        self.menu = MainMenu()
        self.running = False

    # ----- helpers -----------------------------------------------------------
    def _ask(self, prompt):
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return None

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    @staticmethod
    def _pick_index(raw, count):
        if raw is None or not raw.strip().isdigit():
            return None
        index = int(raw.strip())
        if 1 <= index <= count:
            return index
        return None

    def _recover_unfinished_games(self):
        rows = self.db.recover_unfinished_games()
        if rows:
            print(f"检测到 {len(rows)} 场未完成对局（可能因上次异常退出），可通过“继续对局”恢复。")

    # ----- main loop ---------------------------------------------------------
    def run(self):
        self.running = True
        self._recover_unfinished_games()
        try:
            while self.running:
                print(self.menu.render())
                raw = self._ask("请输入功能编号: ")
                if raw is None:
                    break
                if raw.strip().lower() == "c":
                    self.system_config_menu()
                    continue
                choice = self.menu.parse_choice(raw)
                if choice is None:
                    print("输入无效：请输入 1 到 5 之间的数字（或输入 c 进入系统配置）。")
                    continue
                self._dispatch(choice)
        finally:
            self.db.close()

    def _dispatch(self, choice):
        if choice == 5:
            print("感谢使用，再见！")
            self.running = False
        elif choice == 1:
            self.start_new_battle()
        elif choice == 2:
            self.continue_battle()
        elif choice == 3:
            self.view_history()
        elif choice == 4:
            self.analysis_center()

    # ----- battles -----------------------------------------------------------
    def _print_players(self):
        players = self.players.list_players()
        if not players:
            print("（暂无玩家，输入 n 可新建）")
        for player in players:
            print(f"  {player.player_id}  {player.name}")

    def _create_player_interactive(self):
        name = self._ask("请输入玩家昵称: ")
        if name is None:
            return None
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：昵称不能为空，或已达到玩家数量上限。")
        else:
            print(f"已创建玩家 {player.player_id} ({player.name})")
        return player

    def _select_player(self, label, exclude_id=None):
        while True:
            self._print_players()
            raw = self._ask(f"请输入{label}的玩家ID（n=新建玩家，0=取消）: ")
            if raw is None:
                return None
            raw = raw.strip()
            if raw == "0":
                return None
            if raw.lower() == "n":
                created = self._create_player_interactive()
                if created is not None:
                    return created
                continue
            player = self.players.get_player(raw)
            if player is None:
                print("未找到该玩家ID，请重新输入。")
                continue
            if player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def start_new_battle(self):
        print("\n请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        raw = self._ask("请输入编号: ")
        if raw is None or raw.strip() == "0":
            return
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(raw.strip())
        if game_type is None:
            print("输入无效，请输入 0、1 或 2。")
            return
        first = self._select_player("玩家一", None)
        if first is None:
            return
        second = self._select_player("玩家二", first.player_id)
        if second is None:
            return
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        game.start_new()
        game.run()

    def continue_battle(self):
        rows = self.db.get_in_progress_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        names = self._names()
        print("\n未完成对局:")
        for index, row in enumerate(rows, start=1):
            moves = len(row["move_sequence"].split())
            print(f"  {index}. [{GAME_NAMES.get(row['game_type'], row['game_type'])}] "
                  f"{names.get(row['player1_id'], row['player1_id'])} vs "
                  f"{names.get(row['player2_id'], row['player2_id'])} "
                  f"开始于 {fmt_time(row['start_time'])} 已走 {moves} 手")
        raw = self._ask("请选择要继续的对局编号(0=返回): ")
        if raw is None or raw.strip() == "0":
            return
        index = self._pick_index(raw, len(rows))
        if index is None:
            print("输入无效。")
            return
        row = rows[index - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        game_class = GAME_CLASSES.get(row["game_type"])
        if player1 is None or player2 is None or game_class is None:
            print("对局数据缺失，无法继续。")
            return
        game = game_class(player1, player2, self.db, self.config)
        tokens = row["move_sequence"].split()
        try:
            game.resume(row["game_id"], tokens)
        except ValueError as exc:
            print(f"对局数据无法恢复: {exc}")
            return
        game.run()

    # ----- history -----------------------------------------------------------
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = self._names()
        print("\n编号  类型      玩家一        玩家二        开始时间             结束时间             手数  结果  状态")
        for row in rows:
            print(f"{row['game_id']:>4}  "
                  f"{GAME_NAMES.get(row['game_type'], row['game_type']):<8}  "
                  f"{names.get(row['player1_id'], row['player1_id']):<12}  "
                  f"{names.get(row['player2_id'], row['player2_id']):<12}  "
                  f"{fmt_time(row['start_time'])}  {fmt_time(row['end_time'])}  "
                  f"{row['total_moves']:>4}  {row['victory_result'] or '-'}  "
                  f"{STATUS_LABELS.get(row['status'], row['status'])}")
        raw = self._ask("输入对局编号查看操作日志（回车返回）: ")
        if raw and raw.strip().isdigit():
            logs = self.db.get_operation_logs(int(raw.strip()))
            if not logs:
                print("没有该对局的操作日志。")
            for log in logs:
                print(f"  {fmt_time(log['timestamp'])}  {log['action']}  {log['details']}")

    # ----- analysis ----------------------------------------------------------
    def _ask_game_type(self):
        """Return (True, game_type_or_None) or (False, None) when input is invalid."""
        raw = self._ask("统计范围 1.全部 2.五子棋 3.中国象棋: ")
        if raw is None:
            return False, None
        mapping = {"1": None, "2": "gomoku", "3": "xiangqi"}
        if raw.strip() not in mapping:
            print("输入无效。")
            return False, None
        return True, mapping[raw.strip()]

    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print(f"  1. 近{ACTIVITY_WINDOW_DAYS}日对局频次排名（滑动窗口）")
            print("  2. 玩家胜率统计")
            print("  3. 按周/月胜率统计")
            print("  4. 对手等级胜率统计")
            print("  5. 开局高频走法与热力图（五子棋）")
            print("  6. 导出分析结果为CSV")
            print("  0. 返回主菜单")
            raw = self._ask("请输入选项: ")
            if raw is None or raw.strip() == "0":
                return
            choice = raw.strip()
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_player_win_rates()
            elif choice == "3":
                self._show_period_win_rates()
            elif choice == "4":
                self._show_opponent_levels()
            elif choice == "5":
                self._show_openings()
            elif choice == "6":
                self._export_results()
            else:
                print("输入无效，请输入 0 到 6 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(ACTIVITY_WINDOW_DAYS)
        print(f"\n近{ACTIVITY_WINDOW_DAYS}日对局频次排名:")
        if not ranking:
            print("  （近期没有对局记录）")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name}  对局数 {count}")

    def _show_player_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        print("\n玩家胜率（全部 / 五子棋 / 中国象棋）:")
        for player in players:
            rates = [self.analytics.get_win_rate(player.player_id, gt) for gt in (None, "gomoku", "xiangqi")]
            print(f"  {player.name}({player.player_id}): "
                  f"{rates[0]:.2%} / {rates[1]:.2%} / {rates[2]:.2%}")

    def _show_period_win_rates(self):
        ok, game_type = self._ask_game_type()
        if not ok:
            return
        raw = self._ask("统计周期 1.周 2.月: ")
        if raw is None or raw.strip() not in ("1", "2"):
            print("输入无效。")
            return
        period = "weekly" if raw.strip() == "1" else "monthly"
        rows = self.analytics.get_win_rate_by_period(game_type, period)
        if not rows:
            print("没有已结束的对局数据。")
            return
        print(f"\n{'周期' if period == 'weekly' else '月份'}  玩家  胜/场  胜率")
        for row in rows:
            print(f"{row['period']}  {row['player_name']}  {row['wins']}/{row['games']}  {row['win_rate']:.2%}")

    def _show_opponent_levels(self):
        ok, game_type = self._ask_game_type()
        if not ok:
            return
        rows = self.analytics.get_win_rate_by_opponent_level(game_type)
        if not rows:
            print("没有已结束的对局数据。")
            return
        print("\n玩家  对手等级  胜/场  胜率")
        for row in rows:
            print(f"{row['player_name']}  {row['opponent_level']}  {row['wins']}/{row['games']}  {row['win_rate']:.2%}")

    def _show_openings(self):
        patterns = self.analytics.mine_sequence_patterns(game_type="gomoku", min_support=2,
                                                         max_length=4, opening_length=8)
        print("\n高频开局走法序列（五子棋，前8手）:")
        if not patterns:
            print("  （数据不足，无法挖掘高频序列）")
        for sequence, support in patterns[:15]:
            print(f"  {sequence}  支持度 {support}")
        heatmap = self.analytics.build_opening_heatmap("gomoku")
        print("\n开局热力图:")
        print(heatmap["asciiRendering"])

    def _export_results(self):
        print("导出内容: 1.近7日频次排名  2.按周胜率  3.高频走法序列")
        raw = self._ask("请选择导出内容: ")
        if raw is None:
            return
        path = self._ask(f"请输入导出文件路径（默认 {EXPORT_DEFAULT_PATH}）: ")
        if path is None:
            return
        path = path.strip() or EXPORT_DEFAULT_PATH
        try:
            choice = raw.strip()
            if choice == "1":
                result = self.analytics.export_activity_ranking_csv(path, ACTIVITY_WINDOW_DAYS)
            elif choice == "2":
                result = self.analytics.export_win_rate_csv(path, None, "weekly")
            elif choice == "3":
                result = self.analytics.export_pattern_csv(path, "gomoku")
            else:
                print("输入无效。")
                return
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"已导出到 {result['filePath']}")

    # ----- system configuration ---------------------------------------------
    def system_config_menu(self):
        while True:
            style = STYLE_LABELS.get(self.config.display_style, self.config.display_style)
            print("\n========== 系统配置 ==========")
            print("  1. 玩家管理")
            print(f"  2. 棋盘显示样式（当前: {style}）")
            print("  3. 清空所有系统数据（恢复默认状态）")
            print("  0. 返回主菜单")
            raw = self._ask("请输入选项: ")
            if raw is None or raw.strip() == "0":
                return
            choice = raw.strip()
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请输入 0 到 3 之间的数字。")

    def _manage_players(self):
        while True:
            print("\n---------- 玩家管理 ----------")
            self._print_players()
            print(f"  已有 {len(self.players.list_players())} / 最多 {self.players.max_profiles()} 个玩家")
            print("  操作: c=新建  d=删除  0=返回")
            raw = self._ask("请选择操作: ")
            if raw is None or raw.strip() == "0":
                return
            action = raw.strip().lower()
            if action == "c":
                self._create_player_interactive()
            elif action == "d":
                player_id = self._ask("请输入要删除的玩家ID: ")
                if player_id is None:
                    return
                if self.players.delete_player(player_id.strip()):
                    print("已删除该玩家。")
                else:
                    print("未找到该玩家。")
            else:
                print("输入无效。")

    def _switch_display_style(self):
        print("显示样式: 1.紧凑 (compact)  2.标准 (standard)  3.扩展 (expanded)  0.返回")
        raw = self._ask("请选择: ")
        if raw is None:
            return
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        style = mapping.get(raw.strip())
        if style is None:
            if raw.strip() != "0":
                print("输入无效。")
            return
        self.config.set_display_style(style)
        print(f"已切换为{STYLE_LABELS[style]}显示样式。")

    def _clear_all_data(self):
        raw = self._ask("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if raw is None or raw.strip() != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，设置已恢复为默认状态。")
