"""Command line lobby: main menu, battle setup, history and analysis center."""

import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import VALID_DISPLAY_STYLES

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
DEFAULT_EXPORT_PATH = "analysis_export.csv"


def format_timestamp(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    """Top-level menu controller."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- common input helpers -----
    def _ask_int(self, low, high, prompt):
        while True:
            text = input(prompt).strip()
            if not text.isdigit():
                print("输入无效：请输入数字编号。")
                continue
            value = int(text)
            if low <= value <= high:
                return value
            print(f"输入超出范围：请输入 {low}-{high} 之间的数字。")

    def _player_name(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else str(player_id)

    def _load_player(self, player_id):
        player = self.player_manager.get_player(player_id)
        return player if player is not None else Player(player_id, str(player_id))

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    # ----- main loop -----
    def run(self):
        print("=" * 50)
        print("        棋类对战与数据统计系统")
        print("=" * 50)
        self._report_unfinished_battles()
        while True:
            self._print_main_menu()
            choice = self._ask_int(1, 5, "请输入功能编号(1-5): ")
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
        print("\n========== 主菜单 ==========")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def _report_unfinished_battles(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局，可通过“继续对局”恢复。")

    # ----- 1. start new battle -----
    def start_new_battle(self):
        print("\n请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._ask_int(0, 2, "请输入编号: ")
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._select_player("玩家一（先手）")
        if player1 is None:
            return
        player2 = self._select_player("玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.play()

    def _select_player(self, label, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n请选择{label}:")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} (ID: {player.player_id})")
            base = len(players)
            print(f"  {base + 1}. 新建玩家   {base + 2}. 删除玩家   "
                  f"{base + 3}. 系统设置   0. 返回")
            choice = self._ask_int(0, base + 3, "请输入编号: ")
            if choice == 0:
                return None
            if choice <= base:
                selected = players[choice - 1]
                if exclude_id is not None and selected.player_id == exclude_id:
                    print("该玩家已作为另一方，请选择其他玩家。")
                    continue
                return selected
            if choice == base + 1:
                self._create_player()
            elif choice == base + 2:
                self._delete_player()
            else:
                self._system_settings()

    def _create_player(self):
        name = input("请输入玩家名称(1-20字符): ")
        player = self.player_manager.create_player(name)
        if player is None:
            print("创建失败：玩家名称不能为空且不超过20个字符。")
        else:
            print(f"创建成功: {player.name}，玩家ID为 {player.player_id}")

    def _delete_player(self):
        player_id = input("请输入要删除的玩家ID: ").strip()
        if self.player_manager.delete_player(player_id):
            print("玩家档案已删除。")
        else:
            print("未找到该玩家ID。")

    def _system_settings(self):
        while True:
            print("\n========== 系统设置 ==========")
            print(f"玩家档案上限(配置值): {self.config.get_max_player_profiles()}（新建玩家ID不受限制）")
            print(f"当前棋盘显示模式: {self.config.get_display_style()}")
            print("1. 切换棋盘显示模式  2. 清空所有系统数据  0. 返回")
            choice = self._ask_int(0, 2, "请输入编号: ")
            if choice == 0:
                return
            if choice == 1:
                print("显示模式: 1. compact(紧凑)  2. standard(标准)  3. expanded(扩展)")
                index = self._ask_int(1, 3, "请输入编号: ")
                style = VALID_DISPLAY_STYLES[index - 1]
                self.config.set_display_style(style)
                print(f"已切换为 {style} 模式。")
            else:
                confirm = input("此操作将清空全部对战与玩家数据并恢复默认设置，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db.clear_all()
                    self.config.reset_to_default()
                    print("系统数据已清空，已恢复默认状态。")
                else:
                    print("已取消清空操作。")

    # ----- 2. continue battle -----
    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        print("\n未完成对局列表:")
        for index, row in enumerate(unfinished, 1):
            print(f"  {index}. 对局ID {row['game_id']} | {GAME_TYPE_NAMES.get(row['game_type'], row['game_type'])} | "
                  f"{self._player_name(row['player1_id'])} vs {self._player_name(row['player2_id'])} | "
                  f"已走 {row['total_moves']} 步 | 开始于 {format_timestamp(row['start_time'])}")
        if len(unfinished) == 1:
            chosen = unfinished[0]
        else:
            index = self._ask_int(0, len(unfinished), "请选择要继续的对局编号(0 返回): ")
            if index == 0:
                return
            chosen = unfinished[index - 1]
        player1 = self._load_player(chosen["player1_id"])
        player2 = self._load_player(chosen["player2_id"])
        game = self._create_game(chosen["game_type"], player1, player2)
        game.resume(chosen["game_id"], chosen["start_time"], chosen["move_sequence"].split())
        game.play()

    # ----- 3. history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print("\n对局ID  类型      玩家一       玩家二       开始时间             结束时间             "
              "总步数 胜者       结果        状态")
        for row in games:
            winner = self._player_name(row["winner_id"]) if row["winner_id"] else "-"
            print(f"{row['game_id']:<7} {GAME_TYPE_NAMES.get(row['game_type'], row['game_type']):<8} "
                  f"{self._player_name(row['player1_id']):<12} {self._player_name(row['player2_id']):<12} "
                  f"{format_timestamp(row['start_time']):<20} {format_timestamp(row['end_time']):<20} "
                  f"{row['total_moves']:<6} {winner:<10} {(row['victory_result'] or '-'):<11} "
                  f"{row['status']}")
            key = row["key_move_sequence"] or "-"
            print(f"         关键步序: {key}")
        text = input("\n输入对局ID查看操作日志，直接回车返回: ").strip()
        if text.isdigit():
            logs = self.db.list_operation_logs(int(text))
            if not logs:
                print("该对局没有操作日志。")
            for log in logs:
                print(f"  [{format_timestamp(log['timestamp'])}] {log['operation_type']}: {log['description']}")

    # ----- 4. analysis center -----
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 7日对战频次排行")
            print("2. 胜率统计")
            print("3. 开局热力图")
            print("4. 高频走法序列挖掘")
            print("5. 导出CSV")
            print("0. 返回主菜单")
            choice = self._ask_int(0, 5, "请输入编号: ")
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._show_sequences()
            else:
                self._export_csv()

    def _ask_game_type(self, include_all):
        """Returns (ok, game_type). game_type None means all types."""
        if include_all:
            print("请选择游戏类型: 1. 五子棋  2. 中国象棋  3. 全部  0. 返回")
            choice = self._ask_int(0, 3, "请输入编号: ")
        else:
            print("请选择游戏类型: 1. 五子棋  2. 中国象棋  0. 返回")
            choice = self._ask_int(0, 2, "请输入编号: ")
        if choice == 0:
            return False, None
        if choice == 1:
            return True, "gomoku"
        if choice == 2:
            return True, "xiangqi"
        return True, None

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7日暂无对战记录。")
            return
        print("\n最近7日对战频次排行:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名: {name}  对战次数 {count}")

    def _show_win_rates(self):
        ok, game_type = self._ask_game_type(include_all=True)
        if not ok:
            return
        players = self.player_manager.list_players()
        print("\n玩家胜率:")
        if not players:
            print("  暂无玩家。")
        for player in players:
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"  {player.name}: {rate * 100:.2f}%")
        print("请选择统计周期: 1. 周  2. 月  0. 返回")
        period_choice = self._ask_int(0, 2, "请输入编号: ")
        if period_choice == 0:
            return
        period = "weekly" if period_choice == 1 else "monthly"
        stats = self.analytics.get_win_rate_statistics(game_type, period)
        print(f"\n{'周期':<12}{'玩家':<14}{'类型':<10}{'对手水平':<14}{'胜率':<10}{'样本数'}")
        for stat in stats:
            print(f"{stat['period']:<12}{self._player_name(stat['playerId']):<14}"
                  f"{GAME_TYPE_NAMES.get(stat['gameType'], stat['gameType']):<10}"
                  f"{stat['opponentLevel']:<14}{stat['winRate'] * 100:<10.2f}{stat['sampleSize']}")
        if not stats:
            print("暂无已完成的对局数据。")

    def _show_heatmap(self):
        ok, game_type = self._ask_game_type(include_all=False)
        if not ok:
            return
        heatmap = self.analytics.get_opening_heatmap(game_type)
        print()
        print(self.analytics.render_heatmap(heatmap))

    def _show_sequences(self):
        ok, game_type = self._ask_game_type(include_all=False)
        if not ok:
            return
        patterns = self.analytics.mine_opening_patterns(game_type)
        if not patterns:
            print("暂无足够的对局数据进行序列挖掘。")
            return
        print("\n高频开局走法序列(前12步):")
        for pattern in patterns:
            print(f"  {pattern['sequence']}  出现 {pattern['frequency']} 局  支持度 {pattern['support']:.2f}")

    def _export_csv(self):
        path = input(f"请输入导出文件路径(默认 {DEFAULT_EXPORT_PATH}): ").strip() or DEFAULT_EXPORT_PATH
        try:
            written = self.analytics.export_csv(path)
            print(f"分析结果已导出到: {os.path.abspath(written)}")
        except OSError as error:
            print(f"导出失败: {error}")
