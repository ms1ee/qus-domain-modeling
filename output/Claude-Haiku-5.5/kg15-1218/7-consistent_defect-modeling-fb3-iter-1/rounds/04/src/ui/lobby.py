"""Command-line lobby: main menu, battle setup, history, analysis and settings."""

import os
import time

from data.analytics import AnalyticsCenter, GRID_SPECS
from data.exporter import DataExporter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DATA_DIR, DISPLAY_STYLES

MAIN_MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
INVALID_INPUT = "输入无效，请输入菜单中列出的数字编号。"


def format_timestamp(value):
    if value is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(value))


class GameLobby:
    """Interactive lobby that drives every feature of the system."""

    def __init__(self, db_manager, config_manager, input_func=input, output_func=print):
        self.db = db_manager
        self.config = config_manager
        self.input = input_func
        self.output = output_func
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.exit_requested = False

    # ----- basic I/O -----
    def say(self, text=""):
        self.output(text)

    def ask_choice(self, prompt, valid_choices):
        while True:
            raw = self.input(prompt).strip()
            if raw in valid_choices:
                return raw
            self.say(INVALID_INPUT)

    def ask_text(self, prompt):
        return self.input(prompt).strip()

    def name_of(self, player_id):
        if player_id is None:
            return "-"
        row = self.db.get_player(player_id)
        return row["name"] if row is not None else player_id

    def load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, player_id)

    # ----- main flow -----
    def run(self):
        self.say("=" * 44)
        self.say("      欢迎使用棋类对战与数据统计系统")
        self.say("=" * 44)
        self.startup_check()
        dispatch = {
            "1": self.start_new_battle,
            "2": self.continue_battle,
            "3": self.view_history,
            "4": self.analysis_center,
            "5": self.exit_system,
        }
        while not self.exit_requested:
            self.show_main_menu()
            choice = self.ask_choice("请输入功能编号 [1-5]: ", set(dispatch.keys()))
            dispatch[choice]()

    def startup_check(self):
        if not self.config.get("clean_exit", True):
            self.say("检测到上次为异常退出，已从最近的缓存记录（每5步保存一次）恢复数据。")
        unfinished_ids = self.config.get("unfinished_battle_ids", []) or []
        if unfinished_ids:
            self.say(f"上次退出时存在未完成对局：{', '.join(str(i) for i in unfinished_ids)}")
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            self.say(f"当前共有 {len(unfinished)} 局未完成的对局，可通过“继续对局”恢复。")
        self.config.set("clean_exit", False)

    def show_main_menu(self):
        self.say("\n============ 主菜单 ============")
        for index, item in enumerate(MAIN_MENU_ITEMS, 1):
            self.say(f"  {index}. {item}")

    def exit_system(self):
        unfinished = self.db.list_unfinished_games()
        self.config.set("unfinished_battle_ids", [row["game_id"] for row in unfinished])
        self.config.set("last_exit_time", time.time())
        self.config.set("clean_exit", True)
        self.exit_requested = True
        self.say("对局数据已保存，系统已退出。再见！")

    # ----- battles -----
    def start_new_battle(self):
        self.say("\n---- 开始新对局 ----")
        self.say("  1. 五子棋（黑先）")
        self.say("  2. 中国象棋（红先）")
        self.say("  3. 玩家管理与系统设置")
        self.say("  0. 返回主菜单")
        choice = self.ask_choice("请选择: ", {"0", "1", "2", "3"})
        if choice == "0":
            return
        if choice == "3":
            self.settings_menu()
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self.select_player("请选择玩家一（五子棋执黑 / 象棋执红）")
        if player1 is None:
            return
        player2 = self.select_player("请选择玩家二", exclude=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        self.run_game(game)

    def select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            self.say(f"\n{title}")
            if players:
                for index, player in enumerate(players, 1):
                    mark = "（已选为对手）" if player.player_id == exclude else ""
                    self.say(f"  {index}. {player.name}  [ID: {player.player_id}] {mark}")
            else:
                self.say("  （暂无玩家档案）")
            self.say("  n. 新建玩家    0. 返回")
            raw = self.ask_text("请输入编号: ").lower()
            if raw == "0":
                return None
            if raw == "n":
                created = self.create_player_interactive()
                if created is not None:
                    return created
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                chosen = players[int(raw) - 1]
                if chosen.player_id == exclude:
                    self.say("该玩家已被选为对手，请重新选择。")
                    continue
                return chosen
            self.say(INVALID_INPUT)

    def run_game(self, game):
        game.play(self.input, self.say)

    def continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            self.say("当前没有未完成的对局。")
            return
        self.say("\n---- 未完成的对局 ----")
        for index, row in enumerate(unfinished, 1):
            p1 = self.name_of(row["player1_id"])
            p2 = self.name_of(row["player2_id"])
            game_name = GAME_NAMES.get(row["game_type"], row["game_type"])
            self.say(f"  {index}. [{game_name}] {p1} vs {p2}  开始于 "
                     f"{format_timestamp(row['start_time'])}  已走 {row['total_moves']} 步")
        self.say("  0. 返回")
        valid = {str(i) for i in range(len(unfinished) + 1)}
        choice = self.ask_choice("请选择要继续的对局: ", valid)
        if choice == "0":
            return
        row = unfinished[int(choice) - 1]
        player1 = self.load_player(row["player1_id"])
        player2 = self.load_player(row["player2_id"])
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.load_from_database(row["game_id"])
        except ValueError as exc:
            self.say(f"无法恢复对局：{exc}")
            return
        self.say(f"已恢复对局 #{row['game_id']}，共 {len(game.history)} 步。")
        self.run_game(game)

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.say("暂无历史对局记录。")
            return
        header = (f"{'编号':<6}{'类型':<8}{'玩家一':<12}{'玩家二':<12}{'开始时间':<21}"
                  f"{'结束时间':<21}{'步数':<6}{'胜者':<12}{'状态'}")
        self.say(header)
        self.say("-" * len(header))
        for row in games:
            self.say(
                f"{row['game_id']:<6}"
                f"{GAME_NAMES.get(row['game_type'], row['game_type']):<8}"
                f"{self.name_of(row['player1_id']):<12}"
                f"{self.name_of(row['player2_id']):<12}"
                f"{format_timestamp(row['start_time']):<21}"
                f"{format_timestamp(row['end_time']):<21}"
                f"{row['total_moves']:<6}"
                f"{self.name_of(row['winner_id']):<12}"
                f"{'已结束' if row['status'] == 'finished' else '进行中'}"
            )

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            self.say("\n---- 数据分析中心 ----")
            self.say("  1. 近7日对战频次排行（滑动窗口）")
            self.say("  2. 胜率统计（类型 / 周期 / 对手等级）")
            self.say("  3. 开局热力图（ASCII）")
            self.say("  4. 高频走法序列挖掘（SPMF式）")
            self.say("  5. 导出分析结果为CSV")
            self.say("  0. 返回主菜单")
            choice = self.ask_choice("请选择: ", {"0", "1", "2", "3", "4", "5"})
            if choice == "0":
                return
            if choice == "1":
                self.show_activity_ranking()
            elif choice == "2":
                self.show_win_rates()
            elif choice == "3":
                self.show_heatmap()
            elif choice == "4":
                self.show_sequence_patterns()
            elif choice == "5":
                self.export_analysis()

    def show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.say("近7日暂无对战记录。")
            return
        self.say("排名  玩家              对战局数")
        for index, (name, count) in enumerate(ranking, 1):
            self.say(f"{index:<6}{name:<18}{count}")

    def _pick_player(self, title):
        players = self.players.list_players()
        if not players:
            self.say("暂无玩家档案。")
            return None
        self.say(f"\n{title}")
        for index, player in enumerate(players, 1):
            self.say(f"  {index}. {player.name}")
        self.say("  0. 返回")
        choice = self.ask_choice("请选择: ", {str(i) for i in range(len(players) + 1)})
        if choice == "0":
            return None
        return players[int(choice) - 1]

    def _pick_game_type(self, include_all=False):
        self.say("  1. 五子棋")
        self.say("  2. 中国象棋")
        options = {"0", "1", "2"}
        if include_all:
            self.say("  3. 全部类型")
            options.add("3")
        self.say("  0. 返回")
        choice = self.ask_choice("请选择棋类: ", options)
        if choice == "0":
            return None
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        return "all"

    def show_win_rates(self):
        player = self._pick_player("请选择要统计胜率的玩家")
        if player is None:
            return
        for game_type in (None, "gomoku", "xiangqi"):
            label = "全部类型" if game_type is None else GAME_NAMES[game_type]
            games = self.analytics.get_games_played(player.player_id, game_type)
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            self.say(f"[{label}] 对局 {games} 局，胜率 {rate * 100:.1f}%")
            for key, period_rate, total in self.analytics.get_win_rate_by_period(
                    player.player_id, "weekly", game_type):
                self.say(f"    周 {key}: {period_rate * 100:.1f}%（{total} 局）")
            for key, period_rate, total in self.analytics.get_win_rate_by_period(
                    player.player_id, "monthly", game_type):
                self.say(f"    月 {key}: {period_rate * 100:.1f}%（{total} 局）")
            for level, level_rate, total in self.analytics.get_win_rate_by_opponent_level(
                    player.player_id, game_type):
                self.say(f"    对手等级 {level}: {level_rate * 100:.1f}%（{total} 局）")

    def show_heatmap(self):
        self.say("\n请选择热力图的棋类：")
        game_type = self._pick_game_type(include_all=False)
        if game_type is None:
            return
        counts, text = self.analytics.get_opening_heatmap(game_type)
        if not counts:
            self.say("暂无走法数据。")
            return
        self.say(text)

    def show_sequence_patterns(self):
        self.say("\n请选择挖掘的棋类：")
        game_type = self._pick_game_type(include_all=False)
        if game_type is None:
            return
        patterns = self.analytics.mine_sequence_patterns(game_type)
        if not patterns:
            self.say("未发现满足最小支持度的高频走法序列。")
            return
        for pattern in patterns:
            self.say(f"{pattern.frequency:>4} 次  {pattern.moveSequence}")

    def export_analysis(self):
        self.say("导出内容：")
        self.say("  1. 近7日对战频次排行")
        self.say("  2. 胜率统计")
        self.say("  3. 开局热力图数据")
        self.say("  4. 高频走法序列")
        self.say("  0. 返回")
        choice = self.ask_choice("请选择导出内容: ", {"0", "1", "2", "3", "4"})
        if choice == "0":
            return
        builders = {
            "1": self._ranking_export,
            "2": self._win_rate_export,
            "3": self._heatmap_export,
            "4": self._sequence_export,
        }
        result = builders[choice]()
        if result is None:
            return
        title, fields, header, rows = result
        default_path = os.path.join(DATA_DIR, "exports", f"analysis_{choice}_{int(time.time())}.csv")
        raw = self.ask_text(f"请输入导出路径（回车使用 {default_path}）: ")
        path = raw or default_path
        exporter = DataExporter(path)
        exporter.export(title, fields, header, rows)
        self.say(f"导出完成：{path}")

    def _ranking_export(self):
        ranking = self.analytics.get_activity_ranking(7)
        fields = [
            ("rank", "排名，从1开始"),
            ("player_name", "玩家名称"),
            ("battle_count", "近7日参与对局的局数"),
        ]
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, 1)]
        return "近7日对战频次排行", fields, ["rank", "player_name", "battle_count"], rows

    def _win_rate_export(self):
        fields = [
            ("player_id", "玩家ID"),
            ("player_name", "玩家名称"),
            ("game_type", "棋类类型，all表示全部"),
            ("games_played", "已结束对局数"),
            ("win_rate", "胜率（0到1之间的小数）"),
        ]
        rows = []
        for player in self.players.list_players():
            for game_type in (None, "gomoku", "xiangqi"):
                rows.append((
                    player.player_id,
                    player.name,
                    game_type or "all",
                    self.analytics.get_games_played(player.player_id, game_type),
                    f"{self.analytics.get_win_rate(player.player_id, game_type):.4f}",
                ))
        header = ["player_id", "player_name", "game_type", "games_played", "win_rate"]
        return "玩家胜率统计", fields, header, rows

    def _heatmap_export(self):
        game_type = self._pick_game_type(include_all=False)
        if game_type is None:
            return None
        counts, _ = self.analytics.get_opening_heatmap(game_type)
        spec = GRID_SPECS[game_type]
        fields = [
            ("row_label", "棋盘行号"),
            ("col_label", "棋盘列标"),
            ("move_count", "该落点被走过的次数"),
        ]
        rows = []
        for (row, col), count in sorted(counts.items()):
            rows.append((spec["row_labels"][row], spec["labels"][col], count))
        title = f"{GAME_NAMES[game_type]}开局热力图数据"
        return title, fields, ["row_label", "col_label", "move_count"], rows

    def _sequence_export(self):
        game_type = self._pick_game_type(include_all=False)
        if game_type is None:
            return None
        patterns = self.analytics.mine_sequence_patterns(game_type)
        fields = [
            ("move_sequence", "高频连续走法序列"),
            ("frequency", "包含该序列的对局数（支持度）"),
        ]
        rows = [(pattern.moveSequence, pattern.frequency) for pattern in patterns]
        title = f"{GAME_NAMES[game_type]}高频走法序列"
        return title, fields, ["move_sequence", "frequency"], rows

    # ----- settings -----
    def settings_menu(self):
        while True:
            style = self.config.get("display_style", "standard")
            self.say("\n---- 玩家管理与系统设置 ----")
            self.say(f"  当前棋盘显示样式：{STYLE_NAMES.get(style, style)}")
            self.say("  1. 切换棋盘显示样式（紧凑 / 标准 / 扩展）")
            self.say("  2. 新建玩家档案")
            self.say("  3. 删除玩家档案")
            self.say("  4. 清空所有系统数据（恢复默认状态）")
            self.say("  0. 返回")
            choice = self.ask_choice("请选择: ", {"0", "1", "2", "3", "4"})
            if choice == "0":
                return
            if choice == "1":
                self.change_display_style()
            elif choice == "2":
                self.create_player_interactive()
            elif choice == "3":
                self.delete_player_interactive()
            elif choice == "4":
                self.clear_all_data()

    def change_display_style(self):
        self.say("  1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)")
        choice = self.ask_choice("请选择: ", {"1", "2", "3"})
        style = DISPLAY_STYLES[int(choice) - 1]
        self.config.set_display_style(style)
        self.say(f"棋盘显示样式已切换为：{STYLE_NAMES[style]}")

    def create_player_interactive(self):
        if self.players.profile_limit_reached():
            self.say("玩家档案已达到上限（最多10个），请先删除不需要的档案。")
            return None
        name = self.ask_text("请输入新玩家名称（1-20个字符）: ")
        player = self.players.create_player(name)
        if player is None:
            self.say("创建失败：名称为空或超过长度限制。")
            return None
        self.say(f"玩家“{player.name}”创建成功，ID：{player.player_id}")
        return player

    def delete_player_interactive(self):
        players = self.players.list_players()
        if not players:
            self.say("暂无玩家档案。")
            return
        for index, player in enumerate(players, 1):
            self.say(f"  {index}. {player.name}  [ID: {player.player_id}]")
        self.say("  0. 返回")
        choice = self.ask_choice("请选择要删除的玩家: ", {str(i) for i in range(len(players) + 1)})
        if choice == "0":
            return
        player = players[int(choice) - 1]
        confirm = self.ask_text(f"确认删除玩家“{player.name}”？输入 y 确认: ").lower()
        if confirm == "y":
            self.players.delete_player(player.player_id)
            self.say("玩家档案已删除。")
        else:
            self.say("已取消删除。")

    def clear_all_data(self):
        confirm = self.ask_text("此操作将清空全部对局与玩家数据，输入 YES 确认: ")
        if confirm != "YES":
            self.say("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.say("系统数据已清空，已恢复默认状态。")
