"""Game lobby: main menu, battle selection, history, analysis and system configuration."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, VALID_BOARD_STYLES
from utils.console import choose_option, confirm, read_text

STATUS_TEXT = {"finished": "已结束", "ongoing": "进行中", "suspended": "已暂停"}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class Lobby:
    def __init__(self, db_path=None, config=None):
        self.config = config if config is not None else ConfigManager()
        self.db = DatabaseManager(db_path if db_path is not None else self.config.db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ----- main loop -----
    def run(self):
        try:
            self._show_recovery_notice()
            while self.running:
                self._print_main_menu()
                choice = choose_option("请输入功能编号: ", ["1", "2", "3", "4", "5", "c"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    self.exit_system()
                elif choice == "c":
                    self.system_config()
        except (EOFError, KeyboardInterrupt):
            print("\n检测到退出信号，系统已退出。")
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("  1. 开始新对局")
        print("  2. 继续对局")
        print("  3. 查看历史数据")
        print("  4. 数据分析中心")
        print("  5. 退出系统")
        print("  c. 系统配置（玩家管理 / 显示风格 / 清空数据）")

    def _show_recovery_notice(self):
        rows = self.db.get_unfinished_games()
        if rows:
            print(f"检测到 {len(rows)} 局未完成对局，可通过“继续对局”恢复。")

    def exit_system(self):
        self.running = False
        print("感谢使用，再见！")

    # ----- player selection -----
    def _print_players(self, plist):
        for i, p in enumerate(plist, 1):
            print(f"  {i}. {p.name} (ID: {p.player_id})")

    def _select_player(self, title, exclude=None):
        plist = self.players.list_players()
        if not plist:
            print("当前没有玩家，请先在系统配置中创建玩家。")
            return None
        self._print_players(plist)
        options = ["0"] + [str(i) for i in range(1, len(plist) + 1)]
        while True:
            choice = choose_option(f"{title}（输入编号，0 取消）: ", options)
            if choice == "0":
                return None
            player = plist[int(choice) - 1]
            if exclude is not None and player.player_id == exclude.player_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    # ----- battles -----
    def start_new_battle(self):
        print("请选择棋类：1. 五子棋  2. 中国象棋  0. 返回")
        choice = choose_option("请输入编号: ", ["0", "1", "2"])
        if choice == "0":
            return
        if self.players.count_players() < 2:
            print("至少需要两名玩家才能开始对局，请先在系统配置中创建玩家。")
            return
        p1 = self._select_player("请选择玩家一（五子棋黑方 / 象棋红方）")
        if p1 is None:
            return
        p2 = self._select_player("请选择玩家二（五子棋白方 / 象棋黑方）", exclude=p1)
        if p2 is None:
            return
        if choice == "1":
            game = GomokuGame(p1, p2, self.db, self.config)
        else:
            game = XiangqiGame(p1, p2, self.db, self.config)
        game.run()

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("没有可继续的未完成对局。")
            return
        print("未完成对局列表：")
        for i, r in enumerate(rows, 1):
            p1 = self.players.get_player(r["player1_id"])
            p2 = self.players.get_player(r["player2_id"])
            n1 = p1.name if p1 else "(已删除)"
            n2 = p2.name if p2 else "(已删除)"
            print(f"  {i}. [{GAME_NAMES.get(r['game_type'], r['game_type'])}] "
                  f"{n1} vs {n2}  手数:{r['total_moves']}  "
                  f"开始:{_fmt_time(r['start_time'])}  状态:{STATUS_TEXT.get(r['status'], r['status'])}")
        options = ["0"] + [str(i) for i in range(1, len(rows) + 1)]
        choice = choose_option("请选择要继续的对局（0 取消）: ", options)
        if choice == "0":
            return
        row = rows[int(choice) - 1]
        p1 = self.players.get_player(row["player1_id"])
        p2 = self.players.get_player(row["player2_id"])
        if p1 is None or p2 is None:
            print("该对局的玩家已被删除，无法恢复。")
            return
        game_cls = GomokuGame if row["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(p1, p2, self.db, self.config)
        game.game_id = row["game_id"]
        game.start_time = row["start_time"]
        saved_moves = row["move_sequence"].split() if row["move_sequence"] else []
        if not game.restore(saved_moves):
            print("对局数据恢复失败，请检查存档。")
            return
        if game.finished:
            print(f"该对局已结束：{game.result_text()}")
            return
        print("对局已恢复。")
        game.run()

    # ----- history -----
    def view_history(self):
        rows = self.db.get_all_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        print(f"{'ID':>4}  {'类型':<8}{'玩家一(黑/红)':<14}{'玩家二(白/黑)':<14}"
              f"{'开始时间':<21}{'步数':>6}  {'结果':<14}状态")
        for r in rows:
            if r["status"] == "finished":
                result = f"{r['winner_name']} 获胜" if r["winner_name"] else "和棋"
            else:
                result = "-"
            print(f"{r['game_id']:>4}  {GAME_NAMES.get(r['game_type'], r['game_type']):<8}"
                  f"{str(r['p1_name']):<14}{str(r['p2_name']):<14}"
                  f"{_fmt_time(r['start_time']):<21}{r['total_moves']:>6}  "
                  f"{result:<14}{STATUS_TEXT.get(r['status'], r['status'])}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("  1. 七日对局频率排名")
            print("  2. 胜率统计")
            print("  3. 开局热力图与高频开局序列")
            print("  4. 导出分析结果为 CSV")
            print("  0. 返回主菜单")
            choice = choose_option("请输入编号: ", ["0", "1", "2", "3", "4"])
            if choice == "0":
                return
            if choice == "1":
                self._show_activity_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_opening_analysis()
            elif choice == "4":
                self._export_analysis()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对局记录。")
            return
        print("近7天对局频率排名：")
        for i, (name, count) in enumerate(ranking, 1):
            print(f"  {i}. {name}  {count} 局")

    def _show_win_rates(self):
        player = self._select_player("请选择要统计的玩家")
        if player is None:
            return
        print("棋类范围：1. 全部  2. 五子棋  3. 中国象棋  0. 返回")
        choice = choose_option("请输入编号: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        game_type = {"1": None, "2": "gomoku", "3": "xiangqi"}[choice]
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"{player.name} 总胜率: {rate:.2%}")
        for period in ("weekly", "monthly"):
            label = "周" if period == "weekly" else "月"
            data = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not data:
                print(f"  按{label}统计: 暂无数据")
                continue
            print(f"  按{label}统计:")
            for name, r, total in data:
                print(f"    {name}: {r:.2%} ({total} 局)")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if levels:
            print("  按对手水平统计:")
            for level in ("新手", "进阶", "高手"):
                if level in levels:
                    r, total = levels[level]
                    print(f"    对手{level}: {r:.2%} ({total} 局)")
        else:
            print("  按对手水平统计: 暂无数据")

    def _show_opening_analysis(self):
        print(self.analytics.render_opening_heatmap(window=10))
        patterns = self.analytics.get_opening_sequences(window=6, min_support=2, max_length=3)
        if not patterns:
            print("暂无达到支持度的高频开局序列。")
            return
        print("高频开局序列（前6手，SPMF 风格序列模式挖掘）：")
        for pattern, support in patterns[:10]:
            print(f"  {' -> '.join(pattern)}  (出现 {support} 局)")

    def _export_analysis(self):
        path = os.path.join(self.config.data_dir, "analysis_export.csv")
        count = self.analytics.export_csv(path)
        print(f"分析结果已导出 {count} 条记录到: {path}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            print("\n----- 系统配置 -----")
            print("  1. 玩家管理")
            print("  2. 棋盘显示风格")
            print("  3. 清空所有数据")
            print("  0. 返回主菜单")
            choice = choose_option("请输入编号: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._player_menu()
            elif choice == "2":
                self._style_menu()
            elif choice == "3":
                self._clear_all()

    def _player_menu(self):
        while True:
            print("\n----- 玩家管理 -----")
            print("  1. 查看玩家  2. 创建玩家  3. 删除玩家  0. 返回")
            choice = choose_option("请输入编号: ", ["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                plist = self.players.list_players()
                if not plist:
                    print("暂无玩家。")
                else:
                    self._print_players(plist)
            elif choice == "2":
                name = read_text("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print(f"创建失败：{self.players.last_error}")
                else:
                    print(f"创建成功，玩家ID: {player.player_id}")
            elif choice == "3":
                player = self._select_player("请选择要删除的玩家")
                if player is None:
                    continue
                if confirm(f"确认删除玩家 {player.name} 吗？"):
                    if self.players.delete_player(player.player_id):
                        print("玩家已删除。")
                    else:
                        print("删除失败。")

    def _style_menu(self):
        print(f"当前显示风格: {self.config.get_board_style()}")
        print("  1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）  0. 返回")
        choice = choose_option("请输入编号: ", ["0", "1", "2", "3"])
        if choice == "0":
            return
        style = VALID_BOARD_STYLES[int(choice) - 1]
        self.config.set_board_style(style)
        print(f"棋盘显示风格已切换为: {style}")

    def _clear_all(self):
        if not confirm("确认清空所有玩家与对局数据并恢复默认设置吗？此操作不可撤销"):
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        print("系统数据已清空，已恢复默认状态。")
