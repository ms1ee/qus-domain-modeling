"""Interactive console menus for the board game system."""
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_TEXT = {"ongoing": "进行中", "finished": "已结束"}
REASON_TEXT = {"five_in_row": "五连", "forfeit": "认输", "checkmate": "将死", "draw": "和棋"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


class MainMenu:
    """Top-level menu: start, continue, history, analytics, and exit."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ------------------------------------------------------------------ input helpers
    @staticmethod
    def _read_choice(prompt, valid):
        while True:
            value = input(prompt).strip().lower()
            if value in valid:
                return value
            print("输入错误：请输入有效的编号（" + "、".join(valid) + "）。")

    def _select_player(self, label, exclude_id=None):
        players = self.players.list_players()
        if not players:
            print("暂无玩家，请先在系统配置中创建玩家。")
            return None
        print(f"--- 玩家列表 ({label}) ---")
        for player in players:
            print(f"  {player.player_id}. {player.name}")
        while True:
            raw = input("请输入玩家编号(输入0取消): ").strip()
            if raw == "0":
                return None
            if not raw.isdigit():
                print("输入错误：请输入数字编号。")
                continue
            player = self.players.get_player(int(raw))
            if player is None:
                print("未找到该玩家编号。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同。")
                continue
            return player

    # ------------------------------------------------------------------ main loop
    def run(self):
        while True:
            self._print_main_menu()
            choice = self._read_choice("请输入功能编号 (1-5，输入 c 进入系统设置): ",
                                       ["1", "2", "3", "4", "5", "c"])
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "c":
                self.system_config()
            elif choice == "5":
                print("感谢使用，再见！")
                return

    @staticmethod
    def _print_main_menu():
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")

    # ------------------------------------------------------------------ battles
    def start_new_battle(self):
        print("请选择对局类型: 1 五子棋  2 中国象棋  0 返回")
        choice = self._read_choice("请输入编号: ", ["0", "1", "2"])
        if choice == "0":
            return
        game_class = GomokuGame if choice == "1" else XiangqiGame
        player1 = self._select_player("玩家1（五子棋黑子 / 象棋红方）")
        if player1 is None:
            return
        player2 = self._select_player("玩家2", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = game_class(player1, player2, self.db, self.config)
        game.run()

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("没有未完成的对局。")
            return
        print("--- 未完成对局 ---")
        for index, row in enumerate(rows, start=1):
            print(f"{index}. #{row['game_id']} {GAME_NAMES.get(row['game_type'], row['game_type'])} "
                  f"{row['player1_name']} vs {row['player2_name']} "
                  f"开始于 {format_time(row['start_time'])} 已走 {row['total_moves']} 步")
        while True:
            raw = input("请输入要继续的对局编号(输入0取消): ").strip()
            if raw == "0":
                return
            if raw.isdigit() and 1 <= int(raw) <= len(rows):
                row = rows[int(raw) - 1]
                break
            print("输入错误：请输入列表中的有效编号。")
        player1 = Player(row["player1_id"], row["player1_name"])
        player2 = Player(row["player2_id"], row["player2_name"])
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        moves = row["move_sequence"].split()
        try:
            game.resume(row["game_id"], row["start_time"], moves)
        except ValueError as exc:
            print(f"恢复对局失败: {exc}")
            return
        game.run()

    # ------------------------------------------------------------------ history
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无对局记录。")
            return
        for row in rows:
            moves = row["move_sequence"].split()
            key_moves = " ".join(moves[:10]) + (" ..." if len(moves) > 10 else "")
            print("-" * 60)
            print(f"对局编号: {row['game_id']}")
            print(f"游戏类型: {GAME_NAMES.get(row['game_type'], row['game_type'])}")
            print(f"玩家: {row['player1_name']} (ID {row['player1_id']}) vs "
                  f"{row['player2_name']} (ID {row['player2_id']})")
            print(f"开始时间: {format_time(row['start_time'])}")
            print(f"结束时间: {format_time(row['end_time'])}")
            print(f"总步数: {row['total_moves']}")
            print(f"胜者: {row['winner_name'] or '-'}")
            print(f"状态: {STATUS_TEXT.get(row['status'], row['status'])}  "
                  f"结果: {REASON_TEXT.get(row['result_reason'], row['result_reason'] or '-')}")
            print(f"关键走法: {key_moves or '-'}")
            print(f"更新时间: {format_time(row['updated_at'])}")
        print("-" * 60)
        print(f"共 {len(rows)} 条记录")

    # ------------------------------------------------------------------ analytics
    def analysis_center(self):
        while True:
            print("\n---------- 数据分析中心 ----------")
            print("1. 7日对局频次排行")
            print("2. 胜率统计（按游戏类型）")
            print("3. 胜率统计（按周/月）")
            print("4. 胜率统计（按对手等级）")
            print("5. 开局热力图（五子棋）")
            print("6. 高频走法序列挖掘")
            print("7. 导出分析结果 CSV")
            print("0. 返回主菜单")
            choice = self._read_choice("请输入编号: ", ["0", "1", "2", "3", "4", "5", "6", "7"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate_by_type()
            elif choice == "3":
                self._show_win_rate_by_period()
            elif choice == "4":
                self._show_win_rate_by_level()
            elif choice == "5":
                print(self.analytics.render_heatmap(self.analytics.get_opening_heatmap(6)))
            elif choice == "6":
                self._show_patterns()
            elif choice == "7":
                self._export()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对局记录。")
            return
        print("最近7天对局频次排行（滑动窗口）:")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"  {index}. {name}: {count} 局")

    def _choose_game_type(self):
        choice = self._read_choice("游戏类型 1 全部  2 五子棋  3 中国象棋: ", ["1", "2", "3"])
        return {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]

    def _show_win_rate_by_type(self):
        player = self._select_player("查询玩家")
        if player is None:
            return
        for label, game_type in (("全部", None), ("五子棋", "gomoku"), ("中国象棋", "xiangqi")):
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"{player.name} {label}胜率: {rate * 100:.2f}%")

    def _show_win_rate_by_period(self):
        player = self._select_player("查询玩家")
        if player is None:
            return
        period = "weekly" if self._read_choice("统计周期 1 周  2 月: ", ["1", "2"]) == "1" else "monthly"
        game_type = self._choose_game_type()
        rows = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
        if not rows:
            print("暂无已结束的对局数据。")
            return
        for row in rows:
            print(f"{row['period']}: 胜 {row['wins']} / 共 {row['total']} 局，胜率 {row['win_rate'] * 100:.2f}%")

    def _show_win_rate_by_level(self):
        player = self._select_player("查询玩家")
        if player is None:
            return
        game_type = self._choose_game_type()
        for row in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type):
            print(f"对手等级 {row['level']}: 胜 {row['wins']} / 共 {row['total']} 局，"
                  f"胜率 {row['win_rate'] * 100:.2f}%")

    def _show_patterns(self):
        patterns = self.analytics.mine_frequent_sequences("gomoku")
        if not patterns:
            print("暂无足够的五子棋对局数据进行序列挖掘。")
            return
        print("高频开局走法序列（PrefixSpan，最小支持度2）:")
        for pattern, support in patterns[:20]:
            print(f"  {' -> '.join(pattern)}  (支持度 {support})")

    def _export(self):
        path = input("请输入导出文件路径(默认 analysis_export.csv): ").strip() or "analysis_export.csv"
        try:
            count = self.analytics.export_csv(path)
            print(f"已导出 {count} 条记录到 {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ------------------------------------------------------------------ system configuration
    def system_config(self):
        while True:
            print("\n---------- 系统配置 ----------")
            print("1. 玩家管理")
            print("2. 棋盘显示样式（当前: " + self.config.get_board_style() + "）")
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            choice = self._read_choice("请输入编号: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._player_management()
            elif choice == "2":
                self._board_style_menu()
            elif choice == "3":
                self._clear_all()

    def _player_management(self):
        while True:
            print("--- 玩家管理 ---")
            print("1. 创建玩家")
            print("2. 查看玩家")
            print("3. 删除玩家")
            print("0. 返回")
            choice = self._read_choice("请输入编号: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称(1-20字符): ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、超过20个字符或已存在。")
                else:
                    print(f"创建成功，玩家编号 {player.player_id}，名称 {player.name}")
            elif choice == "2":
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for player in players:
                    print(f"  {player.player_id}. {player.name}")
            elif choice == "3":
                player = self._select_player("要删除的玩家")
                if player is None:
                    continue
                if self.players.delete_player(player.player_id):
                    print("删除成功。")
                else:
                    print("删除失败：该玩家存在对局记录，无法删除。")

    def _board_style_menu(self):
        print("棋盘样式: 1 紧凑(compact)  2 标准(standard)  3 扩展(expanded)  0 返回")
        choice = self._read_choice("请输入编号: ", ["0", "1", "2", "3"])
        styles = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice == "0":
            return
        self.config.set_board_style(styles[choice])
        print(f"棋盘样式已切换为 {styles[choice]}。")

    def _clear_all(self):
        answer = input("此操作将清空所有玩家与对局数据，输入 YES 确认: ").strip()
        if answer != "YES":
            print("已取消清空。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
