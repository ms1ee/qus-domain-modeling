"""Menus: main lobby, system configuration, history and analysis center."""
import os
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLES


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


class MainMenu:
    def __init__(self, db_manager, config_manager, export_dir=None):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager, max_players=config_manager.get("max_players", 50))
        self.analytics = AnalyticsCenter(db_manager)
        self.export_dir = export_dir or os.getcwd()

    # ----- generic input helpers -----
    def _ask_number(self, prompt, minimum, maximum):
        while True:
            text = input(prompt).strip()
            if not text:
                return None
            if text.isdigit() and minimum <= int(text) <= maximum:
                return int(text)
            print(f"输入错误：请输入 {minimum} 到 {maximum} 之间的数字，或直接回车取消。")

    def _resolve_player(self, player_id):
        player = self.players.get_player(player_id)
        if player is None:
            player = Player(player_id, f"玩家{player_id}")
        return player

    def _build_game(self, game_type, p1, p2):
        if game_type == "gomoku":
            return GomokuGame(p1, p2, self.db, self.config)
        return XiangqiGame(p1, p2, self.db, self.config)

    def _create_player_interactive(self):
        name = input("请输入新玩家名称（1-12个字符）：").strip()
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、重复、超过长度或已达到玩家数量上限。")
        else:
            print(f"玩家 {player.name} 创建成功，编号 {player.player_id}。")
        return player

    def _print_players(self):
        players = self.players.list_players()
        if not players:
            print("（暂无玩家，请先创建玩家）")
        for p in players:
            print(f"  [{p.player_id}] {p.name}")
        return players

    def _select_player(self, exclude_id=None):
        self._print_players()
        while True:
            text = input("请输入玩家编号（n=新建玩家，回车取消）：").strip().lower()
            if not text:
                return None
            if text == "n":
                player = self._create_player_interactive()
                if player is not None and player.player_id != exclude_id:
                    return player
                if player is not None:
                    print("两名玩家不能相同，请重新选择。")
                continue
            if text.isdigit():
                pid = int(text)
                player = self.players.get_player(pid)
                if player is None:
                    print("未找到该玩家编号。")
                    continue
                if pid == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入错误：请输入玩家编号或 n。")

    # ----- lobby -----
    def _report_recovery(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局，可在“继续对局”中恢复。")

    def _print_main_menu(self):
        print("\n==================== 棋类对战与数据统计系统 ====================")
        print("  1. 开始新对局")
        print("  2. 继续对局")
        print("  3. 查看历史数据")
        print("  4. 数据分析中心")
        print("  5. 退出系统")
        print("  (输入 c 进入系统配置)")
        print("================================================================")

    def run(self):
        try:
            self._report_recovery()
            while True:
                self._print_main_menu()
                choice = input("请输入功能编号 (1-5): ").strip().lower()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                elif choice == "c":
                    self.system_config()
                else:
                    print("输入错误：请输入 1 到 5 之间的数字。")
        except (EOFError, KeyboardInterrupt):
            print("\n系统已退出。")

    # ----- battles -----
    def start_new_battle(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋")
        choice = self._ask_number("请输入编号（回车取消）：", 1, 2)
        if choice is None:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        p1 = self._select_player()
        if p1 is None:
            return
        print("请选择第二位玩家：")
        p2 = self._select_player(exclude_id=p1.player_id)
        if p2 is None:
            return
        game = self._build_game(game_type, p1, p2)
        game.play()

    def continue_battle(self):
        records = self.db.get_unfinished_games()
        if not records:
            print("没有未完成的对局。")
            return
        print("未完成的对局：")
        for idx, rec in enumerate(records, 1):
            p1 = self.db.get_player_name(rec["player1_id"])
            p2 = self.db.get_player_name(rec["player2_id"])
            print(f"  {idx}. 对局#{rec['game_id']} [{rec['game_type']}] {p1} vs {p2} "
                  f"已走 {rec['total_moves']} 步  开始于 {_fmt_time(rec['start_time'])}")
        choice = self._ask_number("请选择要继续的对局编号（回车取消）：", 1, len(records))
        if choice is None:
            return
        rec = records[choice - 1]
        p1 = self._resolve_player(rec["player1_id"])
        p2 = self._resolve_player(rec["player2_id"])
        game = self._build_game(rec["game_type"], p1, p2)
        try:
            game.restore(rec["game_id"], rec["move_sequence"], rec["start_time"])
        except ValueError as exc:
            print(f"恢复对局失败：{exc}")
            return
        game.play()

    def view_history(self):
        games = self.db.fetch_games()
        if not games:
            print("暂无历史对局记录。")
            return
        header = f"{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<17} " \
                 f"{'结束时间':<17} {'步数':>4} {'胜者':<12} {'状态':<8} {'结果'}"
        print(header)
        print("-" * len(header))
        for g in games:
            winner = self.db.get_player_name(g["winner_id"]) if g["winner_id"] else "-"
            print(f"{g['game_id']:>4} {g['game_type']:<8} "
                  f"{self.db.get_player_name(g['player1_id']):<12} "
                  f"{self.db.get_player_name(g['player2_id']):<12} "
                  f"{_fmt_time(g['start_time']):<17} {_fmt_time(g['end_time']):<17} "
                  f"{g['total_moves']:>4} {winner:<12} {g['status']:<8} {g['result_type'] or '-'}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n------------------ 数据分析中心 ------------------")
            print("  1. 近7日对战频率排名")
            print("  2. 胜率统计（按游戏类型/周期/对手等级）")
            print("  3. 高频开局序列挖掘")
            print("  4. 五子棋开局热力图")
            print("  5. 导出分析结果为CSV")
            print("  0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0" or choice == "":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_patterns()
            elif choice == "4":
                counts = self.analytics.opening_heatmap("gomoku", prefix_len=10)
                print(self.analytics.render_heatmap(counts))
            elif choice == "5":
                self._export()
            else:
                print("输入错误：请输入 0 到 5 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对战记录。")
            return
        print("近7日对战频率排名：")
        for i, (name, count) in enumerate(ranking, 1):
            print(f"  {i}. {name}  {count} 局")

    def _show_win_rates(self):
        player = self._select_player()
        if player is None:
            return
        print("游戏类型：1. 全部  2. 五子棋  3. 中国象棋")
        gt_choice = self._ask_number("请选择（回车默认全部）：", 1, 3)
        game_type = {2: "gomoku", 3: "xiangqi"}.get(gt_choice)
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 胜率：{rate:.2%}（已完成 "
              f"{self.analytics.get_finished_count(player.player_id, game_type)} 局）")
        print("按游戏类型：")
        for gt, r in self.analytics.win_rate_by_game_type(player.player_id).items():
            print(f"  {gt}: {r:.2%}")
        print("按周：")
        for label, r in self.analytics.win_rate_by_period(player.player_id, "week", game_type).items():
            print(f"  {label}: {r:.2%}")
        print("按月：")
        for label, r in self.analytics.win_rate_by_period(player.player_id, "month", game_type).items():
            print(f"  {label}: {r:.2%}")
        print("按对手等级：")
        for lvl, r in self.analytics.win_rate_by_opponent_level(player.player_id, game_type).items():
            print(f"  {lvl}: {r:.2%}")

    def _show_patterns(self):
        print("游戏类型：1. 五子棋  2. 中国象棋")
        choice = self._ask_number("请选择（回车取消）：", 1, 2)
        if choice is None:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        patterns = self.analytics.mine_frequent_patterns(game_type, prefix_len=6, min_support=2)
        if not patterns:
            print("没有满足最小支持度的高频序列（需要更多对局数据）。")
            return
        print("高频开局序列（Top 20）：")
        for pattern, support in patterns[:20]:
            print(f"  {' -> '.join(pattern)}  (出现 {support} 局)")

    def _export(self):
        default = os.path.join(self.export_dir, f"analysis_{time.strftime('%Y%m%d_%H%M%S')}.csv")
        path = input(f"请输入导出路径（回车默认 {default}）：").strip() or default
        try:
            self.analytics.export_csv(path, days=7)
            print(f"分析结果已导出到：{path}")
        except OSError as exc:
            print(f"导出失败：{exc}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            style = self.config.get_display_style()
            print("\n------------------ 系统配置 ------------------")
            print(f"  当前棋盘显示模式：{style}")
            print("  1. 玩家管理")
            print("  2. 切换棋盘显示模式")
            print("  3. 清空所有数据（恢复默认状态）")
            print("  0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice in ("", "0"):
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all()
            else:
                print("输入错误：请输入 0 到 3 之间的数字。")

    def _manage_players(self):
        while True:
            self._print_players()
            print("操作：a=新建玩家  d=删除玩家  回车=返回")
            cmd = input("请输入操作: ").strip().lower()
            if cmd in ("", "0"):
                return
            if cmd == "a":
                self._create_player_interactive()
            elif cmd == "d":
                text = input("请输入要删除的玩家编号: ").strip()
                if not text.isdigit():
                    print("输入错误：请输入玩家编号。")
                    continue
                if self.players.delete_player(int(text)):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家。")
            else:
                print("输入错误：请输入 a、d 或回车。")

    def _switch_style(self):
        print("棋盘显示模式：1. compact（紧凑） 2. standard（标准） 3. expanded（扩展）")
        choice = self._ask_number("请选择（回车取消）：", 1, 3)
        if choice is None:
            return
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        print(f"棋盘显示模式已切换为：{style}")

    def _clear_all(self):
        confirm = input("此操作将删除所有玩家与对局数据，输入 YES 确认：").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认设置。")
