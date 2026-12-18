"""Command-line menus: main menu, battle setup, history, analysis and system configuration."""

import time

from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import STYLE_LABELS

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def format_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(timestamp)))


class MainMenu:
    """Top-level interactive menu."""

    def __init__(self, db_manager, config_manager, player_manager, analytics_center):
        self.db = db_manager
        self.config = config_manager
        self.pm = player_manager
        self.analytics = analytics_center

    # ------------------------------------------------------------ main loop
    def run(self):
        self._show_startup_notice()
        while True:
            self._print_main_menu()
            choice = self._read_choice("请输入功能编号 (1-5): ", 1, 5)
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

    def _print_main_menu(self):
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    @staticmethod
    def _read_choice(prompt, low, high):
        while True:
            raw = input(prompt).strip()
            if not raw.isdigit():
                print("输入无效：请输入数字编号。")
                continue
            value = int(raw)
            if low <= value <= high:
                return value
            print(f"输入超出范围：请输入 {low} 到 {high} 之间的数字。")

    def _show_startup_notice(self):
        last_exit = self.db.get_state("last_exit_time")
        if last_exit:
            print(f"上次退出时间：{format_time(int(last_exit))}")
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局（已自动保存），可选择“继续对局”恢复。")

    def exit_system(self):
        self.db.set_state("last_exit_time", str(int(time.time())))
        print("感谢使用，再见！")

    def _player_name(self, player_id):
        player = self.pm.get_player(player_id)
        return player.name if player else f"#{player_id}"

    # ------------------------------------------------------ new battle
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("3. 系统配置")
        print("0. 返回")
        choice = self._read_choice("请选择: ", 0, 3)
        if choice == 0:
            return
        if choice == 3:
            self.system_config()
            return
        pair = self._select_two_players()
        if pair is None:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        game = GAME_CLASSES[game_type](pair[0], pair[1], self.db, self.config)
        game.run()

    def _select_two_players(self):
        players = self.pm.list_players()
        if len(players) < 2:
            print("玩家数量不足 2 人，请先在“系统配置”中创建玩家。")
            return None
        print("\n当前玩家：")
        for player in players:
            print(f"  ID {player.player_id}: {player.name}")
        first = self._pick_player("请输入先手玩家ID（输入 q 取消）: ", players, None)
        if first is None:
            return None
        second = self._pick_player("请输入后手玩家ID（输入 q 取消）: ", players, first)
        if second is None:
            return None
        return first, second

    @staticmethod
    def _pick_player(prompt, players, exclude):
        by_id = {player.player_id: player for player in players}
        while True:
            raw = input(prompt).strip()
            if raw.lower() == "q":
                return None
            if not raw.isdigit():
                print("输入无效：请输入玩家ID数字。")
                continue
            player = by_id.get(int(raw))
            if player is None:
                print("该玩家ID不存在。")
                continue
            if exclude is not None and player.player_id == exclude.player_id:
                print("两名玩家不能相同。")
                continue
            return player

    # ----------------------------------------------------- continue battle
    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        print("\n未完成的对局：")
        by_id = {}
        for row in rows:
            by_id[row["game_id"]] = row
            print(f"  编号 {row['game_id']}  {GAME_NAMES.get(row['game_type'], row['game_type'])}  "
                  f"{self._player_name(row['player1_id'])} vs {self._player_name(row['player2_id'])}  "
                  f"开始于 {format_time(row['start_time'])}  已保存步数 {row['total_moves']}")
        while True:
            raw = input("请输入要继续的对局编号（输入 q 取消）: ").strip()
            if raw.lower() == "q":
                return
            if raw.isdigit() and int(raw) in by_id:
                break
            print("输入无效：请输入列表中的对局编号。")
        row = by_id[int(raw)]
        player1 = self.pm.get_player(row["player1_id"])
        player2 = self.pm.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.resume(row["game_id"])
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print("已恢复对局。")
        game.run()

    # --------------------------------------------------------- history
    def view_history(self):
        rows = self.db.get_all_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print("\n编号 | 类型     | 先手     | 后手     | 开始时间            | 结束时间            | 步数 | 胜者     | 结果   | 状态")
        print("-" * 120)
        for row in rows:
            winner = self._player_name(row["winner_id"]) if row["winner_id"] else "-"
            print(f"{row['game_id']:>4} | {GAME_NAMES.get(row['game_type'], row['game_type']):<6} | "
                  f"{self._player_name(row['player1_id']):<8} | "
                  f"{self._player_name(row['player2_id']):<8} | "
                  f"{format_time(row['start_time']):<19} | {format_time(row['end_time']):<19} | "
                  f"{row['total_moves']:>4} | {winner:<8} | {(row['result_type'] or '-'):<6} | "
                  f"{row['status']}")
        print("\n完整走法序列：")
        for row in rows:
            if row["move_sequence"]:
                print(f"  #{row['game_id']}: {row['move_sequence']}")

    # ------------------------------------------------ analysis center
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 七日对战频率排行")
            print("2. 胜率统计")
            print("3. 开局序列模式与热力图")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._read_choice("请选择: ", 0, 4)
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
        ranking = self.analytics.get_activity_ranking(7)
        print("\n七日对战频率排行（滑动窗口）：")
        if not ranking:
            print("  暂无玩家数据。")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  第{index}名  {name}  对战 {count} 场")

    def _show_win_rate(self):
        raw = input("请输入玩家ID（输入 q 取消）: ").strip()
        if raw.lower() == "q":
            return
        if not raw.isdigit() or self.pm.get_player(int(raw)) is None:
            print("玩家ID无效。")
            return
        player_id = int(raw)
        print("游戏类型：1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._read_choice("请选择: ", 1, 3)
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        name = self._player_name(player_id)
        print(f"\n{name} 的胜率统计：")
        print(f"  总体胜率: {self.analytics.get_win_rate(player_id, game_type):.2%}")
        print("  按周胜率:")
        for period, rate in self.analytics.get_win_rate_by_period(player_id, "week", game_type).items():
            print(f"    {period}: {rate:.2%}")
        print("  按月胜率:")
        for period, rate in self.analytics.get_win_rate_by_period(player_id, "month", game_type).items():
            print(f"    {period}: {rate:.2%}")
        print("  按对手等级胜率:")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player_id, game_type).items():
            print(f"    {level}: {rate:.2%}")

    def _show_heatmap(self):
        patterns, heatmap = self.analytics.get_opening_heatmap("gomoku")
        print("\n高频开局序列模式：")
        if not patterns:
            print("  暂无满足支持度的序列模式。")
        for sequence, support in patterns:
            print(f"  {' -> '.join(sequence)}  (出现 {support} 局)")
        print()
        print(heatmap)

    def _export_csv(self):
        default = "analysis_export.csv"
        path = input(f"请输入导出文件路径（默认 {default}）: ").strip() or default
        try:
            self.analytics.export_csv(path, days=7)
            print(f"分析结果已导出至：{path}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ------------------------------------------------ system configuration
    def system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print("4. 切换棋盘显示样式（当前: "
                  f"{STYLE_LABELS[self.config.get_board_style()]}）")
            print("5. 清空所有系统数据")
            print("0. 返回")
            choice = self._read_choice("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._create_player()
            elif choice == 2:
                self._delete_player()
            elif choice == 3:
                players = self.pm.list_players()
                if not players:
                    print("暂无玩家。")
                for player in players:
                    print(f"  ID {player.player_id}: {player.name}")
            elif choice == 4:
                new_style = self.config.cycle_board_style()
                self.config.save()
                print(f"棋盘显示样式已切换为：{STYLE_LABELS[new_style]}")
            else:
                self._clear_all_data()

    def _create_player(self):
        name = input("请输入玩家名称（最多16字符）: ")
        player = self.pm.create_player(name)
        if player is None:
            print("创建失败：名称为空、过长或已存在。")
        else:
            print(f"玩家创建成功，ID 为 {player.player_id}。")

    def _delete_player(self):
        players = self.pm.list_players()
        if not players:
            print("暂无玩家可删除。")
            return
        for player in players:
            print(f"  ID {player.player_id}: {player.name}")
        raw = input("请输入要删除的玩家ID（输入 q 取消）: ").strip()
        if raw.lower() == "q":
            return
        if not raw.isdigit():
            print("输入无效。")
            return
        if self.pm.delete_player(int(raw)):
            print("玩家已删除。")
        else:
            print("删除失败：玩家不存在或正参与未完成的对局。")

    def _clear_all_data(self):
        confirm = input("此操作将删除所有玩家与对局数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        self.config.save()
        print("系统数据已清空，已恢复默认状态。")
