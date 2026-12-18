"""Console user interface: main menu, battle flows, data analysis and system configuration."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter, CsvExporter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DATA_DIR, VALID_BOARD_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_KEYS = ("gomoku", "xiangqi")
LEVEL_LABELS = {"novice": "新手", "intermediate": "中级", "advanced": "高手"}
STYLE_LABELS = {"compact": "紧凑 (compact)", "standard": "标准 (standard)",
                "expanded": "扩展 (expanded)"}
MAIN_MENU = [
    "开始新对局",
    "继续对局",
    "查看历史数据",
    "数据分析中心",
    "退出系统",
]


def format_time(stamp):
    if not stamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp))


class ConsoleApp:
    def __init__(self, config_manager=None, db_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(self.config.db_path)
        self.players = PlayerManager(self.db)
        self.players.max_players = self.config.max_players
        self.analytics = AnalyticsCenter(self.db)

    # ---- main loop -----------------------------------------------------
    def run(self):
        try:
            self._recover_interrupted()
            while True:
                self._show_main_menu()
                choice = self._read_menu_choice()
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                elif choice == 5:
                    print("感谢使用，再见！")
                    break
                elif choice == "S":
                    self.system_config()
        except (EOFError, KeyboardInterrupt):
            print("\n检测到退出信号，系统已退出。")
        finally:
            self.db.close()

    def _recover_interrupted(self):
        recovered = self.db.recover_interrupted_games()
        if recovered:
            print(f"检测到 {recovered} 个未正常结束的对局，已恢复至最近缓存进度，可在『继续对局』中继续。")

    def _show_main_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        for index, label in enumerate(MAIN_MENU, 1):
            print(f"  {index}. {label}")
        print("  (S. 系统配置)")
        print("------------------------------")

    def _read_menu_choice(self):
        while True:
            raw = input("请选择功能编号(1-5): ").strip()
            if raw.upper() == "S":
                return "S"
            if not raw.isdigit():
                print("输入无效：请输入数字编号 1-5。")
                continue
            value = int(raw)
            if 1 <= value <= len(MAIN_MENU):
                return value
            print("输入无效：编号超出范围，请输入 1-5。")

    def _select_from_list(self, title, labels):
        """Show a numbered list; return the chosen 0-based index or None for 0 (back)."""
        print(title)
        for index, label in enumerate(labels, 1):
            print(f"  {index}. {label}")
        print("  0. 返回")
        while True:
            raw = input("请输入编号: ").strip()
            if not raw.isdigit():
                print("输入无效：请输入数字编号。")
                continue
            value = int(raw)
            if value == 0:
                return None
            if 1 <= value <= len(labels):
                return value - 1
            print("输入无效：编号超出范围。")

    def _player_name(self, player_id):
        if player_id is None:
            return "-"
        player = self.players.get_player(player_id)
        return player.name if player else player_id

    # ---- 2.1 battles ---------------------------------------------------
    def start_new_battle(self):
        choice = self._select_from_list("请选择棋种：", [GAME_LABELS[k] for k in GAME_KEYS])
        if choice is None:
            return
        game_key = GAME_KEYS[choice]
        players = self.players.list_players()
        if len(players) < 2:
            print("玩家数量不足两人，请先在系统配置中创建至少两名玩家。")
            return
        labels = [f"{p.player_id}  {p.name}" for p in players]
        index1 = self._select_from_list("请选择玩家一（五子棋黑子 / 象棋红方，先手）：", labels)
        if index1 is None:
            return
        player1 = players[index1]
        remaining = [p for p in players if p != player1]
        labels2 = [f"{p.player_id}  {p.name}" for p in remaining]
        index2 = self._select_from_list("请选择玩家二：", labels2)
        if index2 is None:
            return
        player2 = remaining[index2]
        game = GAME_CLASSES[game_key](player1, player2, self.db, self.config)
        self._run_game(game)

    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("当前没有可继续的未完成对局。")
            return
        labels = []
        for row in games:
            labels.append(
                f"[{row['game_id']}] {GAME_LABELS.get(row['game_type'], row['game_type'])}  "
                f"{self._player_name(row['player1_id'])} vs {self._player_name(row['player2_id'])}  "
                f"手数:{row['total_moves']}  开始:{format_time(row['start_time'])}"
            )
        index = self._select_from_list("未完成对局列表：", labels)
        if index is None:
            return
        row = games[index]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据已被删除，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        notations = row["move_sequence"].split() if row["move_sequence"] else []
        try:
            game.resume(row["game_id"], row["start_time"], notations)
        except ValueError as exc:
            print(f"恢复失败: {exc}")
            return
        print("对局已恢复。")
        self._run_game(game)

    def _run_game(self, game):
        try:
            result = game.run()
        except Exception as exc:  # keep state recoverable on unexpected failures
            game.suspend()
            print(f"对局异常中断，已保存进度: {exc}")
            return
        if result == "suspended":
            print("对局已暂停。")

    # ---- 2.5 history ---------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n编号 | 棋种 | 玩家一 | 玩家二 | 开始时间 | 结束时间 | 总手数 | 结果 | 状态 | 关键走法")
        for row in games:
            if row["result"] == "win":
                outcome = f"{self._player_name(row['winner_id'])} 获胜"
            elif row["result"] == "draw":
                outcome = "平局"
            else:
                outcome = "-"
            print(
                f"{row['game_id']} | {GAME_LABELS.get(row['game_type'], row['game_type'])} | "
                f"{self._player_name(row['player1_id'])} | {self._player_name(row['player2_id'])} | "
                f"{format_time(row['start_time'])} | {format_time(row['end_time'])} | "
                f"{row['total_moves']} | {outcome} | {row['status']} | "
                f"{row['key_move_sequence'] or '-'}"
            )

    # ---- 2.6 analysis --------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("  1. 近7日对局频次排行")
            print("  2. 胜率统计")
            print("  3. 开局热力图与高频走法序列")
            print("  4. 导出分析结果为 CSV")
            print("  0. 返回主菜单")
            raw = input("请选择分析功能(0-4): ").strip()
            if raw == "0":
                return
            if raw == "1":
                self._show_activity()
            elif raw == "2":
                self._show_win_rate()
            elif raw == "3":
                self._show_patterns()
            elif raw == "4":
                self._export_csv()
            else:
                print("输入无效：请输入 0-4 之间的数字。")

    def _show_activity(self):
        rankings = self.analytics.get_activity_rankings(7)
        if not rankings:
            print("最近7日内暂无对局记录。")
            return
        print("近7日对局频次排行（滑动窗口）：")
        for item in rankings:
            print(f"  第{item.rank}名  {item.player_name:<12} 对局次数: {item.battle_frequency}")

    def _show_win_rate(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        labels = [f"{p.player_id}  {p.name}" for p in players]
        index = self._select_from_list("请选择玩家：", labels)
        if index is None:
            return
        player = players[index]
        type_index = self._select_from_list("请选择棋种：", ["全部"] + [GAME_LABELS[k] for k in GAME_KEYS])
        if type_index is None:
            return
        game_type = None if type_index == 0 else GAME_KEYS[type_index - 1]
        period_index = self._select_from_list("请选择统计周期：", ["按周", "按月"])
        if period_index is None:
            return
        period = "weekly" if period_index == 0 else "monthly"
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 总胜率: {overall:.1%}")
        stats = self.analytics.get_win_rate_statistics(player.player_id, period, game_type)
        if not stats:
            print("暂无已完成的对局统计。")
            return
        for stat in stats:
            print(f"  {stat.period} | {GAME_LABELS.get(stat.game_type, stat.game_type)} | "
                  f"对手水平: {LEVEL_LABELS.get(stat.opponent_level, stat.opponent_level)} | "
                  f"胜率 {stat.win_rate:.1%} | 场次 {stat.battles}")

    def _show_patterns(self):
        index = self._select_from_list("请选择棋种：", [GAME_LABELS[k] for k in GAME_KEYS])
        if index is None:
            return
        game_type = GAME_KEYS[index]
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print(heatmap.ascii_render)
        patterns = self.analytics.mine_opening_patterns(game_type)
        if not patterns:
            print("暂无满足最小支持度的高频走法序列。")
            return
        print("高频走法序列（SPMF 风格序列模式挖掘）：")
        for pattern in patterns:
            print(f"  {pattern.sequence:<24} 支持度 {pattern.support}")

    def _export_csv(self):
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        raw = input(f"请输入导出文件路径(回车默认 {default_path}): ").strip()
        path = raw or default_path
        records = self.analytics.build_export_records()
        try:
            count = CsvExporter(path).export(records)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"已导出 {count} 条分析记录到 {path}")

    # ---- 2.2 system configuration ---------------------------------------
    def system_config(self):
        while True:
            print("\n----- 系统配置 -----")
            print("  1. 玩家管理")
            print("  2. 棋盘显示样式")
            print("  3. 清空所有数据")
            print("  0. 返回主菜单")
            raw = input("请选择配置项(0-3): ").strip()
            if raw == "0":
                return
            if raw == "1":
                self._manage_players()
            elif raw == "2":
                self._set_board_style()
            elif raw == "3":
                self._clear_all_data()
            else:
                print("输入无效：请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n当前玩家 ({len(players)}/{self.players.max_players}):")
            for player in players:
                print(f"  {player.player_id}  {player.name}")
            print("  c. 创建玩家    d. 删除玩家    0. 返回")
            raw = input("请输入操作: ").strip().lower()
            if raw == "0":
                return
            if raw == "c":
                name = input("请输入玩家昵称(1-12 个字符): ")
                player = self.players.create_player(name)
                if player:
                    print(f"已创建玩家 {player.player_id} {player.name}")
                else:
                    print("创建失败：昵称为空、过长或重复，或玩家数量已达上限。")
            elif raw == "d":
                player_id = input("请输入要删除的玩家ID: ")
                if self.players.delete_player(player_id):
                    print("已删除该玩家。")
                else:
                    print("未找到该玩家ID。")
            else:
                print("输入无效，请输入 c、d 或 0。")

    def _set_board_style(self):
        current = STYLE_LABELS.get(self.config.board_style, self.config.board_style)
        index = self._select_from_list(
            f"请选择棋盘显示样式（当前: {current}）：",
            [STYLE_LABELS[style] for style in VALID_BOARD_STYLES],
        )
        if index is None:
            return
        style = VALID_BOARD_STYLES[index]
        self.config.set_board_style(style)
        if self.config.save():
            print(f"已切换为 {STYLE_LABELS[style]} 显示样式。")
        else:
            print("样式已切换，但配置文件保存失败。")

    def _clear_all_data(self):
        raw = input("警告：此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ").strip()
        if raw != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        self.players.max_players = self.config.max_players
        print("已清空所有数据并恢复默认状态。")
