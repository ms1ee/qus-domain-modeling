"""Game lobby: main menu, battles, history, analysis center and system configuration."""

import time

from data.analytics import AnalyticsCenter, EXPORT_KINDS
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import VALID_BOARD_STYLES

MENU_OPTIONS = (
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
)
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"in_progress": "进行中", "interrupted": "已中断", "finished": "已结束"}
RESULT_NAMES = {"win": "胜负已分", "draw": "平局", "forfeit": "认输",
                "resign": "认输", "checkmate": "将死", "stalemate": "困毙",
                "king_captured": "吃帅", None: "-"}
GAME_TYPE_CHOICES = {"gomoku": "gomoku", "xiangqi": "xiangqi", "all": None}
PERIOD_CHOICES = {"1": "weekly", "2": "monthly"}


def format_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class GameLobby:
    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.menu_options = list(MENU_OPTIONS)
        self.selected_option = 0
        self.last_exit_time = self.config.get("last_exit_time")
        self.running = False
        self.active_game = None
        recovered = self.db.recover_interrupted_games()
        if recovered:
            print(f"检测到 {recovered} 场未正常结束的对局，已记录为中断状态，"
                  "可通过 Continue Battle 继续。")

    # ----- input helpers ---------------------------------------------------
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _quick_roster(self):
        return self.players.list_players()[:self.config.max_player_profiles]

    # ----- main loop ---------------------------------------------------------
    def run(self):
        self.running = True
        print("=== 命令行棋类对战与数据统计系统 ===")
        try:
            while self.running:
                self._print_menu()
                self.handle_choice(self._ask("请输入功能编号: "))
        except (EOFError, KeyboardInterrupt):
            print()
            self._shutdown()

    def _print_menu(self):
        print("\n-------- 主菜单 --------")
        for index, option in enumerate(self.menu_options, 1):
            print(f"  {index}. {option}")

    def handle_choice(self, raw):
        if not raw.isdigit() or not 1 <= int(raw) <= len(self.menu_options):
            print("输入无效，请输入 1 到 5 之间的数字编号。")
            return
        self.selected_option = int(raw) - 1
        actions = (self.start_new_battle, self.continue_battle,
                   self.view_history, self.analysis_center)
        if self.selected_option == 4:
            self._shutdown()
            return
        actions[self.selected_option]()

    def _shutdown(self):
        self.last_exit_time = time.time()
        self.config.set("last_exit_time", int(self.last_exit_time))
        self.running = False
        self.db.close_hint = None
        print("系统已退出。未完成的对局已保存，可在下次启动后通过 Continue Battle 继续。")

    def _run_game(self, game):
        self.active_game = game
        try:
            return game.play()
        except KeyboardInterrupt:
            game.suspend()
            raise
        finally:
            self.active_game = None

    # ----- battles -----------------------------------------------------------
    def _choose_game_type(self):
        print("\n选择游戏: 1. 五子棋  2. 中国象棋  3. 系统配置  0. 返回")
        choice = self._ask("请输入编号: ")
        if choice == "1":
            return "gomoku"
        if choice == "2":
            return "xiangqi"
        if choice == "3":
            self.system_configuration()
            return None
        if choice != "0":
            print("输入无效，请重新选择。")
        return None

    def start_new_battle(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        player1 = self._select_player("选择玩家1（红方/黑方先手）", None)
        if player1 is None:
            return
        player2 = self._select_player("选择玩家2", player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        self._run_game(game)

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _select_player(self, title, exclude_id):
        while True:
            roster = self._quick_roster()
            print(f"\n{title}")
            if not roster:
                print("  （暂无玩家档案）")
            for index, player in enumerate(roster, 1):
                print(f"  {index}. {player.name}")
            raw = self._ask("输入编号选择，或直接输入玩家ID（新建/选择），回车取消: ")
            if not raw:
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(roster):
                player = roster[int(raw) - 1]
            else:
                player = self.players.find_by_name(raw)
                if player is None:
                    player = self.players.create_player(raw)
                    if player is None:
                        print("玩家ID不合法（允许字母、数字、汉字、下划线和连字符，1-16个字符）。")
                        continue
                    print(f"已创建玩家 {player.name}")
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("没有可以继续的未完成对局。")
            return
        print("\n未完成的对局:")
        names = {p.player_id: p.name for p in self.players.list_players()}
        for index, row in enumerate(rows, 1):
            print(f"  {index}. [{row['game_id']}] {GAME_NAMES.get(row['game_type'])} "
                  f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')} "
                  f"已走 {row['total_moves']} 手 ({STATUS_NAMES.get(row['status'], row['status'])})")
        raw = self._ask("输入编号继续对局，回车取消: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(rows):
            if raw:
                print("输入无效。")
            return
        row = rows[int(raw) - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("玩家档案缺失，无法恢复该对局。")
            return
        game = self._create_game(row["game_type"], player1, player2)
        game.game_id = row["game_id"]
        notations = row["move_sequence"].split()
        if not game.load_moves(notations):
            print("对局记录损坏，无法恢复。")
            return
        print(f"已恢复 {len(notations)} 手棋。")
        self._run_game(game)

    # ----- history -------------------------------------------------------------
    def view_history(self):
        games = self.db.get_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        print("\n编号  类型      红/先手 vs 黑/后手       开始时间             结束时间             "
              "手数  结果      状态")
        for g in games:
            p1 = names.get(g["player1_id"], "?")
            p2 = names.get(g["player2_id"], "?")
            winner = "" if g["winner_id"] is None else names.get(g["winner_id"], "?")
            result = RESULT_NAMES.get(g["result"], g["result"] or "-")
            if winner:
                result = f"{result}({winner})"
            print(f"{g['game_id']:>4}  {GAME_NAMES.get(g['game_type'], g['game_type']):<8}  "
                  f"{p1} vs {p2:<14} {format_time(g['start_time']):<20} "
                  f"{format_time(g['end_time']):<20} {g['total_moves']:>4}  {result:<12} "
                  f"{STATUS_NAMES.get(g['status'], g['status'])}")
        raw = self._ask("输入对局编号查看详情，回车返回: ")
        if raw.isdigit():
            game = self.db.get_game(int(raw))
            if game is None:
                print("未找到该对局。")
            else:
                self.show_game_details(game)

    def show_game_details(self, game):
        print(f"\n对局 {game['game_id']} 详情：类型 {GAME_NAMES.get(game['game_type'])}，"
              f"状态 {STATUS_NAMES.get(game['status'], game['status'])}")
        print(f"走法序列: {game['move_sequence'] or '（无）'}")
        record = self.db.get_recovery_record(game["game_id"])
        if record:
            print(f"最近缓存: 第 {record['last_cached_move_index']} 手，"
                  f"时间 {format_time(record['cache_timestamp'])}")
        logs = self.db.get_operation_logs(game["game_id"])
        print("操作日志:")
        if not logs:
            print("  （无）")
        for log in logs:
            print(f"  {format_time(log['timestamp'])} {log['operation_type']}: {log['details']}")

    # ----- analysis center -------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n-------- 数据分析中心 --------")
            print("  1. 7日对战频率排行（滑动窗口）")
            print("  2. 胜率统计（游戏类型/时间周期/对手水平）")
            print("  3. 开局热力图（每手计数）")
            print("  4. 高频走法序列挖掘")
            print("  5. 导出分析结果为 CSV")
            print("  0. 返回主菜单")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            actions = {"1": self._analysis_ranking, "2": self._analysis_win_rate,
                       "3": self._analysis_heatmap, "4": self._analysis_patterns,
                       "5": self._analysis_export}
            if choice in actions:
                actions[choice]()
            else:
                print("输入无效，请输入 0 到 5 之间的数字。")

    def _ask_game_type(self):
        raw = self._ask("游戏类型 1. 五子棋 2. 中国象棋 3. 全部: ")
        return {"1": "gomoku", "2": "xiangqi", "3": None}.get(raw, None)

    def _analysis_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n7日对战频率排行:")
        if not ranking:
            print("  （近7日无对战记录）")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name:<16} {count} 场")

    def _analysis_win_rate(self):
        roster = self.players.list_players()
        if not roster:
            print("暂无玩家档案。")
            return
        for index, player in enumerate(roster, 1):
            print(f"  {index}. {player.name}")
        raw = self._ask("选择玩家编号: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(roster):
            print("输入无效。")
            return
        player = roster[int(raw) - 1]
        game_type = self._ask_game_type()
        print(f"\n{player.name} 总胜率: "
              f"{self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        period_raw = self._ask("时间周期 1. 每周 2. 每月: ")
        period = PERIOD_CHOICES.get(period_raw, "weekly")
        by_period = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
        print(f"按{'周' if period == 'weekly' else '月'}统计:")
        for label, rate in by_period.items():
            print(f"  {label}: {rate:.2%}")
        print("按对手水平统计:")
        by_level = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        for level, rate in by_level.items():
            print(f"  {level}: {rate:.2%}")

    def _analysis_heatmap(self):
        game_type = self._ask("游戏类型 1. 五子棋 2. 中国象棋: ")
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(game_type)
        if game_type is None:
            print("输入无效。")
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print()
        print(AnalyticsCenter.render_heatmap(heatmap))

    def _analysis_patterns(self):
        game_type = self._ask_game_type()
        raw = self._ask("最小支持度（默认 2）: ")
        min_support = int(raw) if raw.isdigit() and int(raw) >= 1 else 2
        patterns = self.analytics.mine_move_patterns(game_type, min_support=min_support)
        print("\n高频走法序列:")
        if not patterns:
            print("  （未发现满足支持度的序列）")
        for seq, support in patterns:
            print(f"  {seq}   支持度={support}")

    def _analysis_export(self):
        print("导出类型: 1. ranking(7日排行)  2. win_rate(胜率)  3. patterns(走法序列)")
        raw = self._ask("请输入编号: ")
        kinds = {"1": EXPORT_KINDS[0], "2": EXPORT_KINDS[1], "3": EXPORT_KINDS[2]}
        if raw not in kinds:
            print("输入无效。")
            return
        path = self._ask("导出文件路径（默认 analysis_export.csv）: ") or "analysis_export.csv"
        try:
            info = self.analytics.export_csv(path, kinds[raw])
        except (OSError, ValueError) as exc:
            print(f"导出失败: {exc}")
            return
        print(f"已导出到 {info['filePath']}（包含字段说明表头）。")

    # ----- system configuration --------------------------------------------
    def system_configuration(self):
        while True:
            print("\n-------- 系统配置 --------")
            print("  1. 玩家管理")
            print("  2. 棋盘显示风格（当前: " + self.config.board_style + "）")
            print("  3. 清除所有数据")
            print("  0. 返回")
            choice = self._ask("请输入编号: ")
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_board_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n玩家档案（{len(players)} 个，快速选择显示前 "
                  f"{self.config.max_player_profiles} 个）:")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            print("  c. 新建玩家  d. 删除玩家  0. 返回")
            choice = self._ask("请输入操作: ")
            if choice == "0":
                return
            if choice.lower() == "c":
                name = self._ask("请输入新玩家ID: ")
                player = self.players.create_player(name)
                if player is None:
                    print("玩家ID不合法或已存在。")
                else:
                    print(f"已创建玩家 {player.name}")
            elif choice.lower() == "d":
                raw = self._ask("请输入要删除的玩家编号(ID): ")
                if raw.isdigit() and self.players.delete_player(int(raw)):
                    print("已删除玩家。")
                else:
                    print("未找到该玩家。")
            else:
                print("输入无效。")

    def _set_board_style(self):
        print("棋盘风格: 1. compact  2. standard  3. expanded")
        raw = self._ask("请输入编号: ")
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        style = mapping.get(raw)
        if style not in VALID_BOARD_STYLES:
            print("输入无效。")
            return
        self.config.set("board_style", style)
        print(f"棋盘风格已切换为 {style}。")

    def _clear_all_data(self):
        confirm = self._ask("此操作将清除所有对局、玩家与设置数据，输入 YES 确认: ")
        if confirm != "YES":
            print("已取消清除。")
            return
        self.db.clear_all()
        self.config.reset()
        self.last_exit_time = None
        print("所有数据已清除，系统已恢复默认状态。")
