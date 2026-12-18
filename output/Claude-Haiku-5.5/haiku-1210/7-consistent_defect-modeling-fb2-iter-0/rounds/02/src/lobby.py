"""Main menu / lobby controller for the board game system."""

import time

from data.analytics import AnalyticsCenter
from data.database import STATUS_FINISHED
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import VALID_BOARD_STYLES

MENU_OPTIONS = (
    "开始新对局",
    "继续对局",
    "查看历史数据",
    "数据分析中心",
    "退出系统",
)
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class GameLobby:
    def __init__(self, db_manager, config_manager, input_func=None, output_func=None):
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self._input = input_func or input
        self._print = output_func or print
        self.selected_menu_option = 0
        self.unfinished_battle_detected = False

    # ------------------------------------------------------------------
    # I/O
    # ------------------------------------------------------------------
    def _read(self, prompt):
        try:
            return self._input(prompt)
        except EOFError:
            return None

    def _names(self):
        return {r["player_id"]: r["name"] for r in self.db_manager.list_player_rows()}

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def run(self):
        self._detect_unfinished_battles()
        while True:
            self._show_main_menu()
            choice = self._read_menu_choice()
            if choice is None:
                choice = 5
            if choice == "c":
                self.system_configuration()
                continue
            self.selected_menu_option = choice
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_historical_data()
            elif choice == 4:
                self.data_analysis_center()
            elif choice == 5:
                self._print("感谢使用，再见！")
                break

    def _detect_unfinished_battles(self):
        rows = self.db_manager.list_unfinished_games()
        self.unfinished_battle_detected = len(rows) > 0
        if self.unfinished_battle_detected:
            self._print(f"检测到 {len(rows)} 局未完成对局（上次退出时未结束），可通过“继续对局”恢复。")

    def _show_main_menu(self):
        self._print("\n========== 棋类对战与数据统计系统 ==========")
        for index, label in enumerate(MENU_OPTIONS, start=1):
            self._print(f"  {index}. {label}")
        self._print("  c. 系统配置（棋盘样式 / 玩家管理 / 清空数据）")

    def _read_menu_choice(self):
        while True:
            text = self._read("请选择功能编号(1-5): ")
            if text is None:
                return None
            text = text.strip().lower()
            if text == "c":
                return "c"
            if text.isdigit() and 1 <= int(text) <= len(MENU_OPTIONS):
                return int(text)
            self._print("输入无效，请输入 1-5 之间的数字（或 c 进入系统配置）。")

    def _read_index(self, prompt, upper):
        """Read an integer in [0, upper]; returns None for invalid input or cancel."""
        text = self._read(prompt)
        if text is None:
            return None
        text = text.strip()
        if not text.isdigit() or not (0 <= int(text) <= upper):
            self._print("输入无效，请输入正确的编号。")
            return None
        return int(text)

    # ------------------------------------------------------------------
    # player selection
    # ------------------------------------------------------------------
    def _select_player(self, prompt, exclude=None):
        limit = self.config_manager.max_player_profiles
        profiles = self.player_manager.list_recent_profiles(limit)
        self._print("可选玩家档案:")
        for index, player in enumerate(profiles, start=1):
            self._print(f"  {index}. {player.name}")
        if not profiles:
            self._print("  （暂无玩家，可直接输入新名称创建）")
        while True:
            text = self._read(f"{prompt}（输入编号或名称，0 取消）: ")
            if text is None:
                return None
            text = text.strip()
            if text in ("", "0"):
                return None
            player = None
            if text.isdigit() and 1 <= int(text) <= len(profiles):
                player = profiles[int(text) - 1]
            else:
                player = self.player_manager.get_player_by_name(text)
                if player is None:
                    player = self.player_manager.create_player(text)
                    if player is None:
                        self._print("玩家名称无效（为空、过长或已存在）。")
                        continue
                    self._print(f"已创建新玩家: {player.name}")
            if exclude is not None and player == exclude:
                self._print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def _pick_existing_player(self):
        players = self.player_manager.list_players()
        if not players:
            self._print("暂无玩家档案。")
            return None
        for index, player in enumerate(players, start=1):
            self._print(f"  {index}. {player.name}")
        index = self._read_index("请选择玩家编号（0 取消）: ", len(players))
        if not index:
            return None
        return players[index - 1]

    # ------------------------------------------------------------------
    # 1. start new battle
    # ------------------------------------------------------------------
    def start_new_battle(self):
        self._print("选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_index("请选择: ", 2)
        if not choice:
            return
        player1 = self._select_player("请选择玩家1")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家2", exclude=player1)
        if player2 is None:
            return
        game_cls = GomokuGame if choice == 1 else XiangqiGame
        game = game_cls(player1, player2, self.db_manager, self.config_manager)
        result = game.run()
        if result == "saved":
            self._print("对局已暂存。")

    # ------------------------------------------------------------------
    # 2. continue battle
    # ------------------------------------------------------------------
    def continue_battle(self):
        rows = self.db_manager.list_unfinished_games()
        if not rows:
            self._print("没有可继续的未完成对局。")
            return
        names = self._names()
        self._print("未完成对局:")
        for index, row in enumerate(rows, start=1):
            self._print(
                f"  {index}. #{row['game_id']} {GAME_TYPE_NAMES.get(row['game_type'], row['game_type'])}"
                f" {names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')}"
                f" 步数:{row['total_moves']} 开始:{_fmt_time(row['start_time'])}"
            )
        index = self._read_index("请选择对局编号（0 返回）: ", len(rows))
        if not index:
            return
        record = rows[index - 1]
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self._print("对局玩家档案缺失，无法恢复。")
            return
        game_cls = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(player1, player2, self.db_manager, self.config_manager)
        try:
            game.resume(record["game_id"])
        except ValueError as exc:
            self._print(f"恢复对局失败: {exc}")
            return
        self._print(f"已恢复对局 #{record['game_id']}，共 {len(game.history)} 手。")
        result = game.run()
        if result == "saved":
            self._print("对局已暂存。")

    # ------------------------------------------------------------------
    # 3. historical data
    # ------------------------------------------------------------------
    def view_historical_data(self):
        games = self.db_manager.list_games()
        if not games:
            self._print("暂无历史对局数据。")
            return
        names = self._names()
        self._print(f"{'ID':>4} {'类型':<6} {'玩家1':<10} {'玩家2':<10} {'开始时间':<17} "
                    f"{'结束时间':<17} {'步数':>4} {'结果':<12} {'状态':<11} 关键走法")
        for g in games:
            if g["status"] == STATUS_FINISHED:
                winner = g["winner_id"]
                result = f"胜:{names.get(winner, winner)}" if winner else "和棋"
            else:
                result = "-"
            self._print(
                f"{g['game_id']:>4} {GAME_TYPE_NAMES.get(g['game_type'], g['game_type']):<6} "
                f"{names.get(g['player1_id'], '?'):<10} {names.get(g['player2_id'], '?'):<10} "
                f"{_fmt_time(g['start_time']):<17} {_fmt_time(g['end_time']):<17} "
                f"{g['total_moves']:>4} {result:<12} {g['status']:<11} {g['key_move_sequence']}"
            )

    # ------------------------------------------------------------------
    # 4. data analysis center
    # ------------------------------------------------------------------
    def data_analysis_center(self):
        while True:
            self._print("\n---------- 数据分析中心 ----------")
            self._print("  1. 近7天活跃度排行（滑动窗口）")
            self._print("  2. 玩家胜率统计")
            self._print("  3. 胜率按周/月及对手水平")
            self._print("  4. 开局热力图（ASCII）")
            self._print("  5. 高频走法序列挖掘")
            self._print("  6. 导出分析结果为 CSV")
            self._print("  0. 返回主菜单")
            choice = self._read_index("请选择: ", 6)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_period_win_rate()
            elif choice == 4:
                self._show_heatmap()
            elif choice == 5:
                self._show_sequences()
            elif choice == 6:
                self._export_csv()

    def _choose_game_type(self, allow_all=True):
        upper = 2 if allow_all else 2
        self._print("对局类型: 1. 五子棋  2. 中国象棋" + ("  0. 全部" if allow_all else ""))
        choice = self._read_index("请选择: ", upper)
        if choice is None:
            return "invalid"
        if choice == 0:
            return None
        return "gomoku" if choice == 1 else "xiangqi"

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(AnalyticsCenter.ACTIVITY_WINDOW_DAYS)
        if not ranking:
            self._print("近7天无对战记录。")
            return
        self._print("近7天对战频次排行:")
        for rank, (name, count) in enumerate(ranking, start=1):
            self._print(f"  第{rank}名  {name}  场次: {count}")

    def _show_win_rate(self):
        player = self._pick_existing_player()
        if player is None:
            return
        game_type = self._choose_game_type()
        if game_type == "invalid":
            return
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        self._print(f"{player.name} 的胜率: {rate * 100:.2f}%")

    def _show_period_win_rate(self):
        player = self._pick_existing_player()
        if player is None:
            return
        game_type = self._choose_game_type()
        if game_type == "invalid":
            return
        for period in ("weekly", "monthly"):
            data = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            self._print(f"按{'周' if period == 'weekly' else '月'}胜率:")
            if not data:
                self._print("  （无数据）")
            for key, value in data.items():
                self._print(f"  {key}: {value * 100:.2f}%")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        level_names = {"novice": "新手(<5场)", "intermediate": "进阶(5-19场)", "expert": "高手(>=20场)"}
        self._print("按对手水平胜率:")
        if not levels:
            self._print("  （无数据）")
        for level, value in levels.items():
            self._print(f"  {level_names.get(level, level)}: {value * 100:.2f}%")

    def _show_heatmap(self):
        game_type = self._choose_game_type(allow_all=False)
        if game_type in (None, "invalid"):
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        if not heatmap.counts:
            self._print("暂无可统计的走子数据。")
            return
        self._print(heatmap.render_ascii())

    def _show_sequences(self):
        game_type = self._choose_game_type()
        if game_type == "invalid":
            return
        patterns = self.analytics.mine_move_sequences(game_type, min_support=2, max_length=3)
        if not patterns:
            self._print("未发现满足支持度的高频走法序列。")
            return
        self._print("高频开局走法序列（前20条，按支持度排序）:")
        for sequence, support in patterns[:20]:
            self._print(f"  {sequence}  支持度: {support}")

    def _export_csv(self):
        game_type = self._choose_game_type()
        if game_type == "invalid":
            return
        path = self._read("导出路径（默认 analysis_export.csv）: ")
        if path is None:
            return
        path = path.strip() or "analysis_export.csv"
        try:
            self.analytics.export_csv(path, game_type)
        except OSError as exc:
            self._print(f"导出失败: {exc}")
            return
        self._print(f"分析结果已导出到: {path}")

    # ------------------------------------------------------------------
    # system configuration
    # ------------------------------------------------------------------
    def system_configuration(self):
        while True:
            self._print("\n---------- 系统配置 ----------")
            self._print(f"  当前棋盘样式: {self.config_manager.board_display_style}")
            self._print("  1. 切换棋盘显示样式")
            self._print("  2. 玩家管理")
            self._print("  3. 清空所有数据（恢复默认状态）")
            self._print("  0. 返回")
            choice = self._read_index("请选择: ", 3)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                self._change_board_style()
            elif choice == 2:
                self._manage_players()
            elif choice == 3:
                self._clear_all_data()

    def _change_board_style(self):
        for index, style in enumerate(VALID_BOARD_STYLES, start=1):
            self._print(f"  {index}. {style}")
        choice = self._read_index("请选择样式（0 取消）: ", len(VALID_BOARD_STYLES))
        if not choice:
            return
        self.config_manager.set_board_display_style(VALID_BOARD_STYLES[choice - 1])
        self._print("棋盘显示样式已更新。")

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            self._print("玩家档案:")
            if not players:
                self._print("  （无）")
            for index, player in enumerate(players, start=1):
                self._print(f"  {index}. {player.name} ({player.player_id})")
            self._print("  1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_index("请选择: ", 2)
            if choice is None:
                continue
            if choice == 0:
                return
            if choice == 1:
                name = self._read("请输入新玩家名称: ")
                if name is None:
                    return
                player = self.player_manager.create_player(name)
                self._print(f"已创建玩家: {player.name}" if player else "创建失败（名称无效或已存在）。")
            elif choice == 2:
                if not players:
                    self._print("没有可删除的玩家。")
                    continue
                index = self._read_index("请输入要删除的玩家编号（0 取消）: ", len(players))
                if not index:
                    continue
                target = players[index - 1]
                confirm = self._read(f"确认删除玩家 {target.name}? (y/n): ")
                if confirm and confirm.strip().lower() == "y":
                    self.player_manager.delete_player(target.player_id)
                    self._print("玩家已删除。")

    def _clear_all_data(self):
        confirm = self._read("该操作将删除所有对局与玩家数据并恢复默认配置，输入 YES 确认: ")
        if confirm is None or confirm.strip() != "YES":
            self._print("已取消清空操作。")
            return
        self.db_manager.clear_all_data()
        self.config_manager.reset_to_defaults()
        self.unfinished_battle_detected = False
        self._print("所有数据已清空，系统恢复默认状态。")
