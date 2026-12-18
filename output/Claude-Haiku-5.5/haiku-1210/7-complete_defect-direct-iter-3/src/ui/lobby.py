"""Command line lobby: main menu, system configuration and analysis menus."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES, ConfigManager

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_DIR, "data")
DB_FILE = os.path.join(DATA_DIR, "battle.db")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")

MAIN_MENU = ("开始新对局", "继续对局", "查看历史数据", "数据分析中心", "退出系统")
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_LABELS = {"ongoing": "进行中", "finished": "已完成", "aborted": "已放弃"}
STYLE_CHOICES = {1: "compact", 2: "standard", 3: "expanded"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}


def _ts(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- input helpers -----
    @staticmethod
    def _input(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise SystemExit("\n输入结束，系统退出。")

    def _ask_choice(self, prompt, valid):
        while True:
            raw = self._input(prompt)
            if raw.isdigit() and int(raw) in valid:
                return int(raw)
            print("输入错误，请输入有效的数字选项。")

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    def _player_or_placeholder(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, f"玩家{player_id}")

    # ----- main loop -----
    def _report_unfinished(self):
        unfinished = self.db.query_games(statuses=("ongoing",))
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成对局，可通过“继续对局”恢复。")

    def run(self):
        self._report_unfinished()
        while True:
            print("\n========== 棋类对战与数据统计系统 ==========")
            for index, label in enumerate(MAIN_MENU, start=1):
                print(f"  {index}. {label}")
            choice = self._ask_choice("请选择功能 (1-5): ", range(1, 6))
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                self.exit_system()
                return

    def exit_system(self):
        self.config.set("last_exit_time", int(time.time()))
        print("感谢使用，再见！")

    # ----- players -----
    def _create_player_interactive(self):
        name = self._input("请输入新玩家名称: ")
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：名称不能为空或已存在。")
        else:
            print(f"玩家创建成功，编号 {player.player_id}。")
        return player

    def _select_player(self, title, exclude_id=None):
        while True:
            print(f"\n{title}")
            players = self.player_manager.list_players()
            if not players:
                print("  (暂无玩家)")
            for player in players:
                if player.player_id != exclude_id:
                    print(f"  {player.player_id}. {player.name}")
            raw = self._input("输入玩家编号，或输入 n 新建玩家: ").lower()
            if raw == "n":
                player = self._create_player_interactive()
                if player is not None and player.player_id != exclude_id:
                    return player
                if player is not None:
                    print("两名玩家不能相同，请重新选择。")
                continue
            if raw.isdigit():
                player = self.player_manager.get_player(int(raw))
                if player is None:
                    print("玩家不存在，请重新输入。")
                elif player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                else:
                    return player
                continue
            print("输入错误，请输入玩家编号或 n。")

    # ----- battles -----
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("  1. 五子棋   2. 中国象棋   3. 系统配置   0. 返回")
        choice = self._ask_choice("请选择: ", (0, 1, 2, 3))
        if choice == 0:
            return
        if choice == 3:
            self.system_config()
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        first = self._select_player("请选择先手玩家（五子棋黑方 / 象棋红方）")
        second = self._select_player("请选择后手玩家（五子棋白方 / 象棋黑方）",
                                     exclude_id=first.player_id)
        game = GAME_CLASSES[game_type](first, second, self.db, self.config)
        game.run()

    def continue_battle(self):
        records = self.db.query_games(statuses=("ongoing",))
        if not records:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print("\n--- 未完成对局 ---")
        for index, record in enumerate(records, start=1):
            print(f"  {index}. [{GAME_LABELS.get(record['game_type'], record['game_type'])}] "
                  f"对局#{record['game_id']}  "
                  f"{names.get(record['player1_id'], '?')} vs {names.get(record['player2_id'], '?')}  "
                  f"开始于 {_ts(record['start_time'])}  已走 {record['total_moves']} 手")
        index = self._ask_choice("请选择要继续的对局编号 (0 返回): ", range(0, len(records) + 1))
        if index == 0:
            return
        record = records[index - 1]
        player1 = self._player_or_placeholder(record["player1_id"])
        player2 = self._player_or_placeholder(record["player2_id"])
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        try:
            game.run(record=record)
        except ValueError as error:
            print(f"对局数据损坏，无法恢复：{error}")

    def view_history(self):
        games = self.db.query_games(statuses=None)
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print(f"\n--- 历史对局（共 {len(games)} 场）---")
        for game in reversed(games):
            winner = names.get(game["winner_id"], "-") if game["winner_id"] else "-"
            moves = game["move_sequence"]
            if len(moves) > 60:
                moves = moves[:57] + "..."
            print(f"#{game['game_id']} [{GAME_LABELS.get(game['game_type'])}] "
                  f"{names.get(game['player1_id'], '?')} vs {names.get(game['player2_id'], '?')}")
            print(f"    开始: {_ts(game['start_time'])}  结束: {_ts(game['end_time'])}  "
                  f"手数: {game['total_moves']}  胜者: {winner}  "
                  f"状态: {STATUS_LABELS.get(game['status'], game['status'])}")
            print(f"    步序: {moves or '-'}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("  1. 活跃度排行（滑动窗口，默认7天）")
            print("  2. 胜率统计（类型 / 周期 / 对手等级）")
            print("  3. 开局热力图与高频走法序列")
            print("  4. 导出分析结果为 CSV")
            print("  0. 返回主菜单")
            choice = self._ask_choice("请选择: ", range(0, 5))
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            else:
                self._export_analysis()

    def _show_ranking(self):
        raw = self._input("统计天数（直接回车默认 7）: ")
        if raw == "":
            days = 7
        elif raw.isdigit() and int(raw) > 0:
            days = int(raw)
        else:
            print("天数必须为正整数。")
            return
        ranking = self.analytics.get_activity_ranking(days)
        if not ranking:
            print("暂无活跃数据。")
            return
        print(f"\n最近 {days} 天对局频率排行：")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"  {rank}. {name}  对局数: {count}")

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        print("\n玩家列表：")
        for player in players:
            print(f"  {player.player_id}. {player.name}")
        pid = self._ask_choice("请输入要统计的玩家编号 (0 返回): ",
                               {p.player_id for p in players} | {0})
        if pid == 0:
            return
        print("游戏类型: 1. 全部  2. 五子棋  3. 中国象棋")
        type_choice = self._ask_choice("请选择: ", (1, 2, 3))
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[type_choice]
        print(f"总胜率: {self.analytics.get_win_rate(pid, game_type):.2%}")
        for period in ("weekly", "monthly"):
            rates = self.analytics.get_win_rate_by_period(pid, period, game_type)
            label = "周" if period == "weekly" else "月"
            print(f"按{label}胜率:")
            if not rates:
                print("  暂无数据")
            for key, rate in rates.items():
                print(f"  {key}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(pid, game_type)
        print("按对手等级胜率:")
        for level, rate in levels.items():
            print(f"  {OPPONENT_LABEL(level)}: {rate:.2%}")

    def _show_heatmap(self):
        grid = self.analytics.get_opening_heatmap(first_n=10)
        print(AnalyticsCenter.render_heatmap(grid))
        patterns = self.analytics.get_frequent_sequences("gomoku", length=2, min_support=2)
        print("\n五子棋高频走法序列（前12手内，支持度≥2）：")
        if not patterns:
            print("  暂无满足条件的高频序列。")
        for pattern, support in patterns:
            print(f"  {' → '.join(pattern)}  支持度: {support}")

    def _export_analysis(self):
        print("导出内容: 1. 活跃度排行  2. 胜率统计")
        choice = self._ask_choice("请选择: ", (1, 2))
        path = self._input("请输入导出文件路径（默认 analysis_export.csv）: ") or "analysis_export.csv"
        try:
            if choice == 1:
                raw = self._input("统计天数（直接回车默认 7）: ")
                days = int(raw) if raw.isdigit() and int(raw) > 0 else 7
                result = self.analytics.export_activity_ranking_csv(path, days)
            else:
                result = self.analytics.export_win_rate_csv(path)
            print(f"导出成功：{result}")
        except (OSError, ValueError) as error:
            print(f"导出失败：{error}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("  1. 玩家管理   2. 棋盘显示样式   3. 清空全部数据   0. 返回")
            choice = self._ask_choice("请选择: ", (0, 1, 2, 3))
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._choose_style()
            else:
                self._clear_all()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n--- 玩家管理 ---")
            for player in players:
                print(f"  {player.player_id}. {player.name}")
            if not players:
                print("  (暂无玩家)")
            print("  1. 新建玩家   2. 删除玩家   0. 返回")
            choice = self._ask_choice("请选择: ", (0, 1, 2))
            if choice == 0:
                return
            if choice == 1:
                self._create_player_interactive()
            else:
                raw = self._input("请输入要删除的玩家编号: ")
                if raw.isdigit() and self.player_manager.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在。")

    def _choose_style(self):
        current = self.config.get_display_style()
        print(f"\n当前棋盘样式: {STYLE_LABELS.get(current, current)}")
        print("  1. 紧凑   2. 标准   3. 扩展")
        choice = self._ask_choice("请选择: ", (1, 2, 3))
        style = STYLE_CHOICES[choice]
        if style in DISPLAY_STYLES:
            self.config.set_display_style(style)
            print(f"棋盘样式已切换为: {STYLE_LABELS[style]}")

    def _clear_all(self):
        confirm = self._input("此操作将清空全部数据，请输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清空。")
            return
        self.db.clear_all()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")


def OPPONENT_LABEL(level):
    from data.analytics import OPPONENT_LEVEL_LABELS
    return OPPONENT_LEVEL_LABELS.get(level, level)


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    config = ConfigManager(CONFIG_FILE)
    db = DatabaseManager(DB_FILE)
    try:
        Lobby(db, config).run()
    except KeyboardInterrupt:
        config.set("last_exit_time", int(time.time()))
        print("\n系统已中断退出，未完成的对局已保存。")
    finally:
        db.close()
