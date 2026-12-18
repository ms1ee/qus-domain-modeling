"""Interactive command-line application: lobby, battles, history, analysis and settings."""
import os
import time

from cli import battle_ui
from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from data.exporter import CSVExporter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, DEFAULT_DISPLAY_STYLE, RUNTIME_DIR, ConfigManager

MENU_ITEMS = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}


class MainMenu:
    """Main lobby menu with numeric selection and Chinese error prompts."""

    def __init__(self):
        self.menu_options = list(MENU_ITEMS)
        self.last_selection = None

    def render(self):
        lines = ["=" * 42, "        棋类对战与数据统计系统", "=" * 42]
        for index, option in enumerate(self.menu_options, start=1):
            lines.append(f"  {index}. {option}")
        lines.append("  c. 系统配置（玩家管理 / 显示风格 / 清空数据）")
        lines.append("=" * 42)
        return "\n".join(lines)

    def parse_selection(self, text):
        """Return the chosen option number (1-5). Raises ValueError with a Chinese message."""
        value = (text or "").strip()
        if not value.isdigit():
            raise ValueError("输入无效：请输入数字 1-5 选择功能。")
        number = int(value)
        if not 1 <= number <= len(self.menu_options):
            raise ValueError("选项不存在：请输入 1-5 之间的数字。")
        self.last_selection = number
        return number


class App:
    def __init__(self, config=None, db=None, input_func=input, output=print):
        self.config = config or ConfigManager()
        self.db = db or DatabaseManager(self.config.get_db_path())
        self.input = input_func
        self.output = output
        self.players = PlayerManager(self.db, self.config.get_max_player_profiles())
        self.analytics = AnalyticsCenter(self.db)
        self.menu = MainMenu()
        self.active_game = None
        self._closed = False

    # ----- entry ---------------------------------------------------------
    def run(self):
        try:
            self._report_recovery()
            while True:
                self.output(self.menu.render())
                raw = self._ask("请选择功能编号: ")
                if raw is None:
                    break
                if raw.strip().lower() in ("c", "config"):
                    self.system_config()
                    continue
                try:
                    choice = self.menu.parse_selection(raw)
                except ValueError as error:
                    self.output(str(error))
                    continue
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.data_analysis_center()
                elif choice == 5:
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        """Persist any active battle state and close the database."""
        if self._closed:
            return
        if self.active_game is not None:
            self.active_game.pause()
            self.active_game = None
        self._closed = True
        self.db.close()
        self.output("感谢使用，再见！")

    def _ask(self, prompt):
        try:
            return self.input(prompt)
        except (EOFError, KeyboardInterrupt):
            return None

    def _report_recovery(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            self.output(
                f"检测到 {len(unfinished)} 局未完成对局（已自动保存），可在“继续对局”中恢复。"
            )

    def _name_map(self):
        return {player.player_id: player.name for player in self.players.list_players()}

    def _build_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError("unsupported game type")

    def _run_game(self, game):
        self.active_game = game
        try:
            battle_ui.run_battle(game, self._ask, self.output)
        finally:
            self.active_game = None

    # ----- battles -------------------------------------------------------
    def start_new_battle(self):
        self.output("请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        raw = self._ask("> ")
        if raw is None:
            return
        raw = raw.strip()
        if raw == "0":
            return
        if raw == "1":
            game_type = "gomoku"
        elif raw == "2":
            game_type = "xiangqi"
        else:
            self.output("无效输入：请输入 0、1 或 2。")
            return
        player1 = self._choose_player("玩家一", None)
        if player1 is None:
            return
        player2 = self._choose_player("玩家二", player1)
        if player2 is None:
            return
        game = self._build_game(game_type, player1, player2)
        game.start_new()
        self.output(f"{GAME_TYPE_NAMES[game_type]}对局开始（编号 #{game.game_id}）")
        self._run_game(game)

    def _choose_player(self, label, exclude):
        while True:
            players = self.players.list_players()
            self.output(f"请选择{label}：输入玩家ID；输入 n 新建玩家；输入 0 返回")
            if not players:
                self.output("  （暂无玩家档案）")
            for player in players:
                self.output(f"  {player.player_id}  {player.name}")
            raw = self._ask("> ")
            if raw is None:
                return None
            raw = raw.strip()
            if raw == "0":
                return None
            if raw.lower() == "n":
                name = self._ask("请输入新玩家名称: ")
                if name is None:
                    return None
                player = self.players.create_player(name)
                if player is None:
                    self.output("创建失败：名称无效或玩家档案已达上限。")
                    continue
                self.output(f"已创建玩家 {player.name}（ID: {player.player_id}）")
                return player
            player = self.players.get_player(raw.upper())
            if player is None:
                self.output("未找到该玩家ID，请重新输入。")
                continue
            if exclude is not None and player.player_id == exclude.player_id:
                self.output("两名玩家不能相同，请重新选择。")
                continue
            return player

    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            self.output("没有未完成的对局。")
            return
        names = self._name_map()
        self.output("未完成的对局：")
        for index, row in enumerate(games, start=1):
            self.output(
                f"  {index}. #{row['battle_id']} {GAME_TYPE_NAMES.get(row['game_type'], row['game_type'])} "
                f"{names.get(row['player1_id'], row['player1_id'])} vs "
                f"{names.get(row['player2_id'], row['player2_id'])} "
                f"已走 {row['total_moves']} 手"
            )
        raw = self._ask("请选择要继续的对局编号（0 返回）: ")
        if raw is None:
            return
        raw = raw.strip()
        if raw == "0":
            return
        if not raw.isdigit() or not 1 <= int(raw) <= len(games):
            self.output("无效输入：请输入列表中的编号。")
            return
        row = games[int(raw) - 1]
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        game = self._build_game(row["game_type"], player1, player2)
        game.resume(row["battle_id"], row["start_time"], row["move_sequence"])
        self.output(f"已恢复对局 #{row['battle_id']}，当前已走 {game.total_moves()} 手")
        self._run_game(game)

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        if player is None:
            return Player(player_id, f"{player_id}(已删除)")
        return player

    # ----- history -------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.output("暂无历史对局记录。")
            return
        names = self._name_map()
        self.output("编号  类型      玩家一          玩家二          开始时间             结束时间             手数  结果      状态")
        for row in games:
            start = _format_time(row["start_time"])
            end = _format_time(row["end_time"]) if row["end_time"] else "-"
            winner = names.get(row["winner_id"], row["winner_id"]) if row["winner_id"] else "-"
            result = row["victory_result"] or "-"
            self.output(
                f"#{row['battle_id']:<5} {GAME_TYPE_NAMES.get(row['game_type'], row['game_type']):<8} "
                f"{names.get(row['player1_id'], row['player1_id']):<15} "
                f"{names.get(row['player2_id'], row['player2_id']):<15} "
                f"{start:<20} {end:<20} {row['total_moves']:<5} {result}({winner})  {row['status']}"
            )
            if row["key_move_sequence"]:
                self.output(f"      关键走法: {row['key_move_sequence']}")

    # ----- analysis center -------------------------------------------------
    def data_analysis_center(self):
        while True:
            self.output("=== 数据分析中心 ===")
            self.output("  1. 近7日对局频次排名")
            self.output("  2. 胜率统计")
            self.output("  3. 开局热力图")
            self.output("  4. 高频走法序列挖掘")
            self.output("  5. 导出分析结果（CSV）")
            self.output("  0. 返回主菜单")
            raw = self._ask("请选择: ")
            if raw is None:
                return
            raw = raw.strip()
            if raw == "0":
                return
            if raw == "1":
                self._show_activity()
            elif raw == "2":
                self._show_win_rate()
            elif raw == "3":
                game_type = self._choose_game_type_for_analysis()
                if game_type:
                    self.output(self.analytics.build_opening_heatmap(game_type))
            elif raw == "4":
                self._show_sequences()
            elif raw == "5":
                self._export()
            else:
                self.output("无效输入：请输入 0-5 之间的数字。")

    def _choose_game_type_for_analysis(self):
        self.output("请选择棋类：1. 五子棋  2. 中国象棋  0. 返回")
        raw = (self._ask("> ") or "").strip()
        if raw == "1":
            return "gomoku"
        if raw == "2":
            return "xiangqi"
        if raw != "0":
            self.output("无效输入。")
        return None

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        if not ranking:
            self.output("近7日暂无对局记录。")
            return
        self.output("排名  玩家            近7日对局次数")
        for index, (name, count) in enumerate(ranking, start=1):
            self.output(f"{index:<5} {name:<15} {count}")

    def _show_win_rate(self):
        raw = (self._ask("请输入玩家ID（0 返回）: ") or "").strip()
        if not raw or raw == "0":
            return
        player = self.players.get_player(raw.upper())
        if player is None:
            self.output("未找到该玩家ID。")
            return
        self.output("棋类范围：1. 全部  2. 五子棋  3. 中国象棋")
        choice = (self._ask("> ") or "").strip()
        game_type = {"2": "gomoku", "3": "xiangqi"}.get(choice)
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        self.output(f"{player.name} 总胜率：{rate:.2%}")
        self.output("统计周期：1. 周  2. 月")
        period_choice = (self._ask("> ") or "").strip()
        period = "monthly" if period_choice == "2" else "weekly"
        for label, period_rate, total in self.analytics.get_win_rate_by_period(
            player.player_id, period, game_type
        ):
            self.output(f"  {label}: 胜率 {period_rate:.2%}（{total} 局）")
        self.output("按对手水平统计：")
        level_names = {"strong": "强", "medium": "中", "weak": "弱", "unrated": "未评级"}
        for level, (level_rate, total) in self.analytics.get_win_rate_by_opponent_level(
            player.player_id, game_type
        ).items():
            self.output(f"  对手{level_names.get(level, level)}: 胜率 {level_rate:.2%}（{total} 局）")

    def _show_sequences(self):
        game_type = self._choose_game_type_for_analysis()
        if not game_type:
            return
        patterns = self.analytics.mine_frequent_sequences(game_type)
        if not patterns:
            self.output("数据不足，未发现高频走法序列。")
            return
        self.output("高频走法序列（支持度 = 出现的对局数）：")
        for pattern, support in patterns:
            self.output(f"  {' -> '.join(pattern)}   支持度 {support}")

    def _export(self):
        self.output("导出内容：1. 活跃度排名  2. 胜率统计  3. 高频走法序列  0. 返回")
        raw = (self._ask("> ") or "").strip()
        kinds = {"1": "activity", "2": "win_rate", "3": "sequences"}
        if raw not in kinds:
            return
        kind = kinds[raw]
        default_path = os.path.join(
            RUNTIME_DIR, "exports", f"{kind}_{time.strftime('%Y%m%d_%H%M%S')}.csv"
        )
        path = (self._ask(f"输出路径（回车使用 {default_path}）: ") or "").strip() or default_path
        headers, rows, descriptions = self.analytics.build_export_rows(kind)
        written = CSVExporter(path, include_header=True).export(kind, headers, rows, descriptions)
        self.output(f"已导出 {len(rows)} 条记录到: {written}")

    # ----- system configuration -------------------------------------------
    def system_config(self):
        while True:
            self.output("=== 系统配置 ===")
            self.output(f"  1. 切换棋盘显示风格（当前：{self.config.get_display_style()}）")
            self.output("  2. 新建玩家档案")
            self.output("  3. 删除玩家档案")
            self.output("  4. 查看玩家档案")
            self.output("  5. 清空所有系统数据（恢复默认状态）")
            self.output("  0. 返回主菜单")
            raw = self._ask("请选择: ")
            if raw is None:
                return
            raw = raw.strip()
            if raw == "0":
                return
            if raw == "1":
                self._configure_style()
            elif raw == "2":
                name = self._ask("请输入玩家名称: ")
                player = self.players.create_player(name or "")
                if player is None:
                    self.output("创建失败：名称无效或玩家档案已达上限。")
                else:
                    self.output(f"已创建玩家 {player.name}（ID: {player.player_id}）")
            elif raw == "3":
                pid = (self._ask("请输入要删除的玩家ID: ") or "").strip().upper()
                if self.players.delete_player(pid):
                    self.output("玩家档案已删除。")
                else:
                    self.output("未找到该玩家ID。")
            elif raw == "4":
                players = self.players.list_players()
                if not players:
                    self.output("暂无玩家档案。")
                for player in players:
                    self.output(f"  {player.player_id}  {player.name}")
            elif raw == "5":
                confirm = (self._ask("此操作将清空全部数据，输入 YES 确认: ") or "").strip()
                if confirm == "YES":
                    self.db.clear_all_data()
                    self.config.reset_to_defaults()
                    self.output("系统数据已清空，已恢复默认设置。")
                else:
                    self.output("已取消清空操作。")
            else:
                self.output("无效输入：请输入 0-5 之间的数字。")

    def _configure_style(self):
        self.output("显示风格：1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）")
        raw = (self._ask("> ") or "").strip().lower()
        style = STYLE_CHOICES.get(raw, raw)
        if style not in DISPLAY_STYLES:
            self.output("无效的显示风格。")
            return
        if self.config.set_display_style(style):
            self.output(f"显示风格已切换为 {style}")
        else:
            self.output(f"显示风格保持为 {DEFAULT_DISPLAY_STYLE}")


def _format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))
