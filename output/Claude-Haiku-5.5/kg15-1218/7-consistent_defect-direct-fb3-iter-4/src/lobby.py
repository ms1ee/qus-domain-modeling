"""Command-line lobby: main menu, battle selection, history, analysis and system settings."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLES, DEFAULT_DB_PATH, STORAGE_DIR

STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
LEVEL_NAMES = {
    "strong": "强对手(胜率>=60%)",
    "medium": "中等对手(40%-60%)",
    "weak": "弱对手(胜率<40%)",
}


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    """Owns the application services and drives every menu of the system."""

    def __init__(self):
        self.config = ConfigManager()
        self.db = DatabaseManager(DEFAULT_DB_PATH)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self._show_recovery_notice()

    def close(self):
        self.db.close()

    # ------------------------------------------------------------------ helpers
    def _show_recovery_notice(self):
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局，可通过『继续对局』恢复。")

    def _read_choice(self, max_option):
        """Read a numeric option in [0, max_option]; re-prompt on invalid input."""
        while True:
            text = input(f"请输入选项编号(0-{max_option}): ").strip()
            if text.isdigit() and 0 <= int(text) <= max_option:
                return int(text)
            print(f"输入无效，请输入 0 到 {max_option} 之间的数字。")

    def _select_player(self, title, exclude_id=None):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案，请先在『系统配置』中创建玩家。")
            return None
        while True:
            print(f"\n--- {title} ---")
            for index, player in enumerate(players, 1):
                print(f"{index}. {player.name} (ID: {player.player_id})")
            print("0. 返回")
            choice = self._read_choice(len(players))
            if choice == 0:
                return None
            player = players[choice - 1]
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能是同一人，请重新选择。")
                continue
            return player

    # --------------------------------------------------------------- main loop
    def run(self):
        try:
            while True:
                print("\n========== 棋类对战与数据统计系统 ==========")
                print("1. 开始新对局")
                print("2. 继续对局")
                print("3. 查看历史数据")
                print("4. 数据分析中心")
                print("5. 退出系统")
                choice = self._read_choice(5)
                if choice == 1:
                    self._start_new_battle()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_center()
                elif choice == 5 or choice == 0:
                    print("感谢使用，系统已退出。")
                    return
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，系统已退出。")

    # ---------------------------------------------------------- battle modules
    def _start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回")
        choice = self._read_choice(3)
        if choice == 0:
            return
        if choice == 3:
            self._system_config()
            return
        player1 = self._select_player("选择玩家一 (五子棋黑子 / 象棋红方)")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家二 (五子棋白子 / 象棋黑方)", exclude_id=player1.player_id)
        if player2 is None:
            return
        if choice == 1:
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.run()

    def _continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            print("没有可以继续的未完成对局。")
            return
        print("\n--- 未完成的对局 ---")
        for index, record in enumerate(unfinished, 1):
            p1 = self.players.get_player(record["player1_id"])
            p2 = self.players.get_player(record["player2_id"])
            names = f"{p1.name if p1 else '已删除'} vs {p2.name if p2 else '已删除'}"
            print(f"{index}. [{GAME_TYPE_NAMES.get(record['game_type'], record['game_type'])}] "
                  f"对局#{record['game_id']} {names} 开始于 {format_time(record['start_time'])}")
        print("0. 返回")
        choice = self._read_choice(len(unfinished))
        if choice == 0:
            return
        record = unfinished[choice - 1]
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("参与对局的玩家档案已被删除，无法恢复该对局。")
            return
        game_class = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_class.from_state(record["state"], p1, p2, self.db, self.config,
                                     game_id=record["game_id"])
        game.run()

    # ---------------------------------------------------------- history module
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p["player_id"]: p["name"] for p in self.db.list_players()}
        print("\n--- 历史对局记录 ---")
        for game in games:
            p1 = names.get(game["player1_id"], "已删除")
            p2 = names.get(game["player2_id"], "已删除")
            winner = names.get(game["winner_id"], "-") if game["winner_id"] is not None else "-"
            print(f"对局#{game['game_id']} [{GAME_TYPE_NAMES.get(game['game_type'])}] {p1} vs {p2}")
            print(f"  开始: {format_time(game['start_time'])}  结束: {format_time(game['end_time'])}")
            print(f"  总步数: {game['total_moves']}  胜者: {winner}  状态: {game['status']}")
            sequence = game["move_sequence"] or "-"
            print(f"  关键走法序列: {sequence}")

    # ------------------------------------------------------ analysis center
    def _analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 近7日对局频次排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频序列")
            print("4. 导出分析结果(CSV)")
            print("0. 返回主菜单")
            choice = self._read_choice(4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._export_analysis()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日暂无对局记录。")
            return
        print("\n--- 近7日对局频次排行 (滑动窗口) ---")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index}. {name}: {count} 局")

    def _choose_game_type_filter(self):
        print("对局类型: 1. 全部 2. 五子棋 3. 中国象棋 0. 返回")
        choice = self._read_choice(3)
        if choice == 0:
            return False, None
        return True, {1: None, 2: "gomoku", 3: "xiangqi"}[choice]

    def _show_win_rate(self):
        player = self._select_player("选择要统计的玩家")
        if player is None:
            return
        ok, game_type = self._choose_game_type_filter()
        if not ok:
            return
        pid = player.player_id
        rate = self.analytics.get_win_rate(pid, game_type)
        print(f"\n--- {player.name} 胜率统计 ---")
        print(f"总胜率: {rate * 100:.1f}%")
        for period, label in (("weekly", "周度"), ("monthly", "月度")):
            stats = self.analytics.get_win_rate_by_period(pid, period, game_type)
            print(f"{label}胜率:")
            if not stats:
                print("  暂无数据")
            for key, value in stats.items():
                print(f"  {key}: {value * 100:.1f}%")
        levels = self.analytics.get_win_rate_by_opponent_level(pid, game_type)
        print("对手等级胜率:")
        for level in ("strong", "medium", "weak"):
            info = levels[level]
            print(f"  {LEVEL_NAMES[level]}: {info['games']} 局, 胜率 {info['win_rate'] * 100:.1f}%")

    def _show_heatmap(self):
        print("1. 五子棋 2. 中国象棋 0. 返回")
        choice = self._read_choice(2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        print(f"\n--- {GAME_TYPE_NAMES[game_type]} 开局热力图 ---")
        print(self.analytics.render_heatmap(game_type))
        for length in (2, 3):
            sequences = self.analytics.get_frequent_sequences(game_type, length, 2)[:10]
            print(f"\n高频连续走法序列(长度{length}):")
            if not sequences:
                print("  暂无满足支持度的序列")
            for pattern, support in sequences:
                print(f"  {' -> '.join(pattern)}  (出现于 {support} 局)")

    def _export_analysis(self):
        default_path = os.path.join(STORAGE_DIR, "analysis_export.csv")
        path = input(f"导出路径(回车默认 {default_path}): ").strip() or default_path
        try:
            self.analytics.export_csv(path)
            print(f"分析结果已导出到: {path}")
        except OSError as error:
            print(f"导出失败: {error}")

    # ------------------------------------------------------- system config
    def _system_config(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 玩家档案管理")
            print("2. 切换棋盘显示样式")
            print("3. 清空全部系统数据")
            print("0. 返回")
            choice = self._read_choice(3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._switch_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            print("\n--- 玩家档案管理 ---")
            print("1. 查看玩家列表")
            print("2. 创建玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = self._read_choice(3)
            if choice == 0:
                return
            if choice == 1:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家档案。")
                for player in players:
                    print(f"ID: {player.player_id}  名称: {player.name}")
            elif choice == 2:
                name = input("请输入新玩家名称(最多20字符): ")
                player = self.players.create_player(name)
                if player is None:
                    if self.players.list_players().__len__() >= PlayerManager.MAX_PROFILES:
                        print("玩家档案已满(最多10个)，请先删除部分玩家。")
                    else:
                        print("创建失败：名称无效或已存在。")
                else:
                    print(f"玩家创建成功: {player.name} (ID: {player.player_id})")
            elif choice == 3:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家档案。")
                    continue
                for player in players:
                    print(f"ID: {player.player_id}  名称: {player.name}")
                text = input("请输入要删除的玩家ID(回车取消): ").strip()
                if not text.isdigit():
                    print("已取消。")
                    continue
                if self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家ID。")

    def _switch_style(self):
        print("\n--- 棋盘显示样式 ---")
        for index, style in enumerate(DISPLAY_STYLES, 1):
            print(f"{index}. {STYLE_NAMES[style]} ({style})")
        print("0. 返回")
        choice = self._read_choice(len(DISPLAY_STYLES))
        if choice == 0:
            return
        style = DISPLAY_STYLES[choice - 1]
        if self.config.set_display_style(style):
            print(f"显示样式已切换为: {STYLE_NAMES[style]}")
        else:
            print("切换失败。")

    def _clear_all_data(self):
        answer = input("该操作将清空全部数据并恢复默认设置，输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")
