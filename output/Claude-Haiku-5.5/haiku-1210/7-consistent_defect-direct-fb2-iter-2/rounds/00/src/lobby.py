"""Lobby: main menu, battle creation/continuation, history, analysis and configuration screens."""

import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
MAIN_MENU_ITEMS = (
    "开始新对局 (Start New Battle)",
    "继续对局 (Continue Battle)",
    "查看历史数据 (View Historical Data)",
    "数据分析中心 (Data Analysis Center)",
    "退出系统 (Exit System)",
)
STYLE_LABELS = {
    "compact": "紧凑 (compact)",
    "standard": "标准 (standard)",
    "expanded": "展开 (expanded)",
}
LEVEL_LABELS = {
    "novice": "新手对手(0-4局)",
    "intermediate": "进阶对手(5-19局)",
    "expert": "高手对手(20局以上)",
}


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    def _read_number(self, prompt, valid):
        valid = sorted(valid)
        while True:
            raw = input(prompt).strip()
            if raw.isdigit() and int(raw) in valid:
                return int(raw)
            print(f"输入无效，请输入 {valid[0]}-{valid[-1]} 之间的数字。")

    def _read_text(self, prompt):
        return input(prompt).strip()

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        self._report_unfinished()
        while True:
            self._print_main_menu()
            choice = self._read_number("请输入功能编号 [1-5]: ", range(1, 6))
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                print("感谢使用，再见！")
                return

    def _print_main_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        for index, item in enumerate(MAIN_MENU_ITEMS, start=1):
            print(f"{index}. {item}")

    def _report_unfinished(self):
        rows = self.db.fetch_unfinished_games()
        if rows:
            print(f"检测到 {len(rows)} 局未完成的对局（可能因上次异常退出），可通过【继续对局】恢复。")

    # ------------------------------------------------------------------
    # Start new battle (with system configuration)
    # ------------------------------------------------------------------
    def start_new_battle(self):
        while True:
            print("\n== 开始新对局 ==")
            print("1. 五子棋 (Gomoku)")
            print("2. 中国象棋 (Chinese Chess)")
            print("3. 系统配置 (System Configuration)")
            print("0. 返回主菜单")
            choice = self._read_number("请选择 [0-3]: ", range(0, 4))
            if choice == 0:
                return
            if choice in (1, 2):
                game_type = "gomoku" if choice == 1 else "xiangqi"
                self._start_game(game_type)
            else:
                self.system_configuration()

    def _start_game(self, game_type):
        player1 = self._select_player("选择【第一玩家】")
        if player1 is None:
            return
        player2 = self._select_player("选择【第二玩家】", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        result = game.run()
        if result == "saved":
            print("未完成对局已保存。")

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            if not players:
                print("  （暂无玩家档案）")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            print("输入玩家ID选择；输入 n 新建玩家；输入 0 返回")
            raw = self._read_text("> ").lower()
            if raw == "0":
                return None
            if raw == "n":
                player = self._create_player_interactive()
                if player is not None:
                    return player
                continue
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None:
                    print("该玩家ID不存在，请重新输入。")
                elif exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                else:
                    return player
                continue
            print("输入无效，请输入玩家ID、n 或 0。")

    def _create_player_interactive(self):
        name = self._read_text("请输入新玩家名称: ")
        player = self.players.create_player(name)
        if player is None:
            print(self.players.last_error)
            return None
        print(f"已创建玩家 [{player.player_id}] {player.name}")
        return player

    # ------------------------------------------------------------------
    # Continue battle (state recovery)
    # ------------------------------------------------------------------
    def continue_battle(self):
        rows = self.db.fetch_unfinished_games()
        if not rows:
            print("没有未完成的对局。")
            return
        print("\n== 未完成的对局 ==")
        valid = []
        for row in rows:
            valid.append(row["game_id"])
            print(f"  [{row['game_id']}] {GAME_LABELS.get(row['game_type'], row['game_type'])} | "
                  f"{row['player1_name'] or '?'} vs {row['player2_name'] or '?'} | "
                  f"开始 {format_time(row['start_time'])} | 已走 {len(row['move_sequence'].split())} 步")
        print("输入对局ID继续；输入 0 返回")
        choice = self._read_number("请选择: ", [0] + valid)
        if choice == 0:
            return
        row = next(r for r in rows if r["game_id"] == choice)
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("该对局的玩家档案已被删除，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.restore_from_record(row["game_id"], row["start_time"], row["move_sequence"].split())
        except ValueError as error:
            print(f"对局数据恢复失败：{error}")
            return
        result = game.run()
        if result == "saved":
            print("未完成对局已保存。")

    # ------------------------------------------------------------------
    # Historical data
    # ------------------------------------------------------------------
    def view_history(self):
        rows = self.db.fetch_games()
        print("\n== 历史对局记录 ==")
        if not rows:
            print("暂无对局记录。")
            return
        header = f"{'ID':>4} | {'类型':<8} | {'玩家1':<10} | {'玩家2':<10} | {'开始时间':<16} | {'结束时间':<16} | {'步数':>4} | {'胜者':<10} | 状态"
        print(header)
        print("-" * len(header))
        for row in rows:
            print(f"{row['game_id']:>4} | {GAME_LABELS.get(row['game_type'], row['game_type']):<8} | "
                  f"{(row['player1_name'] or '?'):<10} | {(row['player2_name'] or '?'):<10} | "
                  f"{format_time(row['start_time']):<16} | {format_time(row['end_time']):<16} | "
                  f"{row['total_moves']:>4} | {(row['winner_name'] or '-'):<10} | "
                  f"{'已结束' if row['status'] == 'finished' else '未完成'}")
        input("\n按回车返回主菜单...")

    # ------------------------------------------------------------------
    # Data analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n== 数据分析中心 ==")
            print("1. 近7日对局频率排行 (Activity Ranking)")
            print("2. 胜率统计 (Win Rate)")
            print("3. 开局热力图与高频走法序列 (Opening Heatmap)")
            print("4. 导出分析结果 CSV (Export)")
            print("0. 返回主菜单")
            choice = self._read_number("请选择 [0-4]: ", range(0, 5))
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_csv()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(days=7)
        print("\n== 近7日对局频率排行 ==")
        if not ranking:
            print("近7日内暂无对局记录。")
            return
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"{index:>3}. {name:<16} 对局数: {count}")

    def _choose_game_type(self, include_all=False):
        """Returns 'gomoku', 'xiangqi', None (all types) or 'cancel'."""
        print("请选择对局类型:")
        print("1. 五子棋")
        print("2. 中国象棋")
        if include_all:
            print("3. 全部类型")
        print("0. 返回")
        valid = [0, 1, 2] + ([3] if include_all else [])
        choice = self._read_number("请选择: ", valid)
        if choice == 0:
            return "cancel"
        if choice == 1:
            return "gomoku"
        if choice == 2:
            return "xiangqi"
        return None

    def _ask_player_id(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return None
        for player in players:
            print(f"  [{player.player_id}] {player.name}")
        raw = self._read_text("请输入玩家ID（0 返回）: ")
        if not raw.isdigit() or int(raw) == 0:
            return None
        player = self.players.get_player(int(raw))
        if player is None:
            print("该玩家ID不存在。")
            return None
        return player.player_id

    def _show_win_rate(self):
        player_id = self._ask_player_id()
        if player_id is None:
            return
        game_type = self._choose_game_type(include_all=True)
        if game_type == "cancel":
            return
        print("\n== 胜率统计 ==")
        overall = self.analytics.get_win_rate(player_id, game_type)
        print(f"总胜率: {overall:.1%}")
        weekly = self.analytics.get_win_rate_by_period(player_id, "weekly", game_type)
        print("按周胜率:")
        for label, rate in weekly.items():
            print(f"  {label}: {rate:.1%}")
        monthly = self.analytics.get_win_rate_by_period(player_id, "monthly", game_type)
        print("按月胜率:")
        for label, rate in monthly.items():
            print(f"  {label}: {rate:.1%}")
        print("按对手等级胜率:")
        levels = self.analytics.get_win_rate_by_opponent_level(player_id, game_type)
        for key, info in levels.items():
            print(f"  {LEVEL_LABELS[key]}: {info['games']} 局, 胜率 {info['win_rate']:.1%}")

    def _show_heatmap(self):
        game_type = self._choose_game_type(include_all=False)
        if game_type == "cancel":
            return
        print()
        print(self.analytics.render_heatmap(game_type))
        patterns = self.analytics.get_opening_patterns(game_type)
        print("\n高频走法序列 (Frequent Move Sequences):")
        if not patterns:
            print("  数据不足，未发现高频序列。")
        for pattern, support in patterns[:10]:
            print(f"  {' -> '.join(pattern)}  (出现于 {support} 局)")

    def _export_csv(self):
        path = self._read_text("导出文件路径 [默认 analysis_report.csv]: ") or "analysis_report.csv"
        if self.analytics.export_csv(path):
            print(f"分析结果已导出至: {path}")
        else:
            print("导出失败，请检查路径是否可写。")

    # ------------------------------------------------------------------
    # System configuration
    # ------------------------------------------------------------------
    def system_configuration(self):
        while True:
            print("\n== 系统配置 ==")
            print("1. 玩家管理 (Player Management)")
            print("2. 棋盘显示样式 (Board Style)")
            print("3. 清空所有数据 (Clear All Data)")
            print("0. 返回")
            choice = self._read_number("请选择 [0-3]: ", range(0, 4))
            if choice == 0:
                return
            if choice == 1:
                self.manage_players()
            elif choice == 2:
                self.set_board_style()
            else:
                self.clear_all_data()

    def manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n== 玩家管理（当前 {len(players)}/{PlayerManager.MAX_PROFILES} 个档案）==")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_number("请选择 [0-2]: ", range(0, 3))
            if choice == 0:
                return
            if choice == 1:
                self._create_player_interactive()
            else:
                raw = self._read_text("请输入要删除的玩家ID: ")
                if raw.isdigit() and self.players.delete_player(int(raw)):
                    print("玩家档案已删除（历史对局记录保留）。")
                else:
                    print("删除失败：玩家ID不存在。")

    def set_board_style(self):
        print("\n== 棋盘显示样式 ==")
        current = self.config.get_board_style()
        print(f"当前样式: {STYLE_LABELS.get(current, current)}")
        styles = list(BOARD_STYLES)
        for index, style in enumerate(styles, start=1):
            print(f"{index}. {STYLE_LABELS[style]}")
        print("0. 返回")
        choice = self._read_number("请选择 [0-3]: ", range(0, len(styles) + 1))
        if choice == 0:
            return
        self.config.set_board_style(styles[choice - 1])
        print(f"棋盘样式已切换为: {STYLE_LABELS[styles[choice - 1]]}")

    def clear_all_data(self):
        answer = self._read_text("此操作将清空所有玩家与对局数据并恢复默认设置，输入 YES 确认: ")
        if answer != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
