"""Command line user interface: main menu, battles, history, analysis and configuration."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import Player, PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

DEFAULT_DB_PATH = os.path.join("data", "battle.db")
EXPORT_PATH = os.path.join("data", "analysis_export.csv")
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_OPTIONS = {1: "compact", 2: "standard", 3: "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
OPPONENT_LEVEL_NAMES = {"novice": "新手(<5局)", "intermediate": "中级(5-19局)",
                        "expert": "高手(>=20局)"}


class App:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- top level -----------------------------------------------------
    def run(self):
        try:
            self._notify_unfinished()
            while True:
                self._print_main_menu()
                choice = input("请输入功能编号: ").strip().lower()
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
                    print("输入无效，请输入 1-5 之间的数字（或输入 c 进入系统配置）")
        finally:
            self.db.close()

    @staticmethod
    def _print_main_menu():
        print("\n==============================")
        print("   棋类对战与数据统计系统")
        print("==============================")
        print("1. Start New Battle     (开始新对局)")
        print("2. Continue Battle      (继续对局)")
        print("3. View Historical Data (查看历史数据)")
        print("4. Data Analysis Center (数据分析中心)")
        print("5. Exit System          (退出系统)")
        print("c. System Configuration (系统配置)")

    def _notify_unfinished(self):
        count = len(self.db.load_active_games())
        if count:
            print(f"检测到 {count} 局未完成的对局，可通过'Continue Battle'继续")

    @staticmethod
    def _read_index(prompt, valid):
        """Read an integer choice from the valid set, re-prompting on bad input."""
        while True:
            raw = input(prompt).strip()
            if raw.isdigit() and int(raw) in valid:
                return int(raw)
            print("输入无效，请输入有效的数字编号: "
                  + ", ".join(str(v) for v in sorted(valid)))

    @staticmethod
    def _format_time(timestamp):
        if not timestamp:
            return "-"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"已删除玩家{player_id}")

    # ----- start / continue battles --------------------------------------
    def start_new_battle(self):
        print("请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_index("请输入: ", {0, 1, 2})
        if choice == 0:
            return
        game_cls = GomokuGame if choice == 1 else XiangqiGame
        player1 = self._select_player("玩家一")
        if player1 is None:
            return
        player2 = self._select_player("玩家二", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = game_cls(player1, player2, self.db, self.config)
        self._run_game(game)

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n--- 选择{title} ---")
            if not players:
                print("（暂无玩家，请先新建）")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            raw = input("输入玩家编号选择；n 新建玩家；0 取消: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                name = input("请输入新玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、已存在、过长或玩家数量已达上限(10)")
                    continue
                print(f"已创建玩家: {player.name}")
                return player
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None:
                    print("玩家编号不存在，请重新选择")
                    continue
                if player.player_id == exclude_id:
                    print("两位玩家不能相同，请重新选择")
                    continue
                return player
            print("输入无效，请输入玩家编号、n 或 0")

    def continue_battle(self):
        rows = self.db.load_active_games()
        if not rows:
            print("没有未完成的对局")
            return
        names = self.db.get_player_names()
        print("\n--- 未完成对局 ---")
        for idx, row in enumerate(rows, 1):
            moves = len(row["move_sequence"].split()) if row["move_sequence"] else 0
            print(f"  {idx}. [{GAME_NAMES.get(row['game_type'], row['game_type'])}] "
                  f"{names.get(row['player1_id'], '未知')} vs {names.get(row['player2_id'], '未知')}  "
                  f"已走 {moves} 步  保存于 {self._format_time(row['saved_at'])}")
        choice = self._read_index("请选择要继续的对局编号(0返回): ", set(range(0, len(rows) + 1)))
        if choice == 0:
            return
        row = rows[choice - 1]
        game_cls = GAME_CLASSES.get(row["game_type"])
        if game_cls is None:
            print("未知的对局类型，无法恢复")
            return
        player1 = self._load_player(row["player1_id"])
        player2 = self._load_player(row["player2_id"])
        game = game_cls(player1, player2, self.db, self.config)
        moves = row["move_sequence"].split() if row["move_sequence"] else []
        try:
            game.start(game_id=row["game_id"], start_time=row["start_time"])
            game.replay(moves)
        except ValueError as exc:
            print(f"恢复失败: {exc}")
            return
        print(f"已恢复对局，共 {len(moves)} 步")
        self._run_game(game)

    def _run_game(self, game):
        try:
            result = game.run()
        except (KeyboardInterrupt, EOFError):
            if not game.finished:
                game.save_and_exit()
            print("\n检测到异常中断，对局已保存，可通过'Continue Battle'恢复")
            raise
        if result == "suspended":
            print("对局已暂存")

    # ----- history -------------------------------------------------------
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录")
            return
        print("\n--- 历史对局 ---")
        print(f"{'ID':>4} {'类型':<8} {'玩家一':<12} {'玩家二':<12} {'开始时间':<17} "
              f"{'结束时间':<17} {'步数':>4} {'结果':<10} {'状态'}")
        names = self.db.get_player_names()
        for g in games:
            if g["status"] == "finished":
                if g["winner_id"] is None:
                    result = "和棋"
                else:
                    result = f"胜: {names.get(g['winner_id'], '未知')}"
            else:
                result = "-"
            status = "已结束" if g["status"] == "finished" else "进行中"
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{g['player1_name'] or '未知':<12} {g['player2_name'] or '未知':<12} "
                  f"{self._format_time(g['start_time']):<17} "
                  f"{self._format_time(g['end_time']):<17} {g['total_moves']:>4} "
                  f"{result:<10} {status}")
        raw = input("输入对局编号查看走法详情（回车返回）: ").strip()
        if not raw:
            return
        if not raw.isdigit():
            print("输入无效")
            return
        target = [g for g in games if g["game_id"] == int(raw)]
        if not target:
            print("对局编号不存在")
            return
        moves = target[0]["move_sequence"].split()
        print(f"对局 {raw} 走法（共 {len(moves)} 步）:")
        for start in range(0, len(moves), 10):
            chunk = moves[start:start + 10]
            print(f"  {start + 1:>3}: " + "  ".join(chunk))

    # ----- analysis ------------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近7日对局频率排行")
            print("2. 玩家胜率统计（按类型）")
            print("3. 玩家胜率（按周/月）")
            print("4. 玩家胜率（按对手等级）")
            print("5. 开局模式挖掘与热力图")
            print("6. 导出分析结果为 CSV")
            print("0. 返回主菜单")
            choice = self._read_index("请选择: ", set(range(0, 7)))
            if choice == 0:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_period_rates()
            elif choice == 4:
                self._show_opponent_rates()
            elif choice == 5:
                self._show_openings()
            elif choice == 6:
                self._export_csv()

    def _pick_player_id(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家")
            return None
        for player in players:
            print(f"  [{player.player_id}] {player.name}")
        raw = input("请输入玩家编号（回车取消）: ").strip()
        if not raw.isdigit() or self.players.get_player(int(raw)) is None:
            if raw:
                print("玩家编号无效")
            return None
        return int(raw)

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对局记录")
            return
        print("近7日对局频率排行:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  {rank:>2}. {name:<12} {count} 局")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家")
            return
        for player in players:
            overall = self.analytics.get_win_rate(player.player_id)
            gomoku = self.analytics.get_win_rate(player.player_id, "gomoku")
            xiangqi = self.analytics.get_win_rate(player.player_id, "xiangqi")
            print(f"{player.name}: 总胜率 {overall:.1%}  五子棋 {gomoku:.1%}  中国象棋 {xiangqi:.1%}")

    def _show_period_rates(self):
        print("请选择玩家:")
        player_id = self._pick_player_id()
        if player_id is None:
            return
        period = "weekly" if self._read_index("统计周期 1.周 2.月: ", {1, 2}) == 1 else "monthly"
        rows = self.analytics.get_win_rate_by_period(player_id, period)
        if not rows:
            print("该玩家暂无已结束的对局")
            return
        for label, total, wins, rate in rows:
            print(f"  {label}: 场次 {total}  胜场 {wins}  胜率 {rate:.1%}")

    def _show_opponent_rates(self):
        print("请选择玩家:")
        player_id = self._pick_player_id()
        if player_id is None:
            return
        rates = self.analytics.get_win_rate_by_opponent_level(player_id)
        for level, rate in rates.items():
            print(f"  对手{OPPONENT_LEVEL_NAMES[level]}: 胜率 {rate:.1%}")

    def _show_openings(self):
        print(self.analytics.get_opening_heatmap("gomoku"))
        for game_type in ("gomoku", "xiangqi"):
            patterns = self.analytics.get_opening_patterns(game_type)
            print(f"\n{GAME_NAMES[game_type]} 高频开局序列（SPMF/PrefixSpan）:")
            if not patterns:
                print("  暂无足够数据")
            for pattern, support in patterns[:10]:
                print(f"  {' '.join(pattern):<30} 出现 {support} 次")

    def _export_csv(self):
        raw = input(f"导出路径（回车默认 {EXPORT_PATH}）: ").strip()
        path = raw or EXPORT_PATH
        try:
            saved = self.analytics.export_csv(path)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"分析结果已导出到: {saved}")

    # ----- system configuration -------------------------------------------
    def system_config(self):
        while True:
            print("\n--- 系统配置 ---")
            print("1. 玩家管理")
            print("2. 棋盘显示风格（当前: "
                  f"{STYLE_NAMES.get(self.config.get_board_style(), '标准')}）")
            print("3. 清空全部数据")
            print("0. 返回主菜单")
            choice = self._read_index("请选择: ", {0, 1, 2, 3})
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._set_board_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n--- 玩家管理（{len(players)}/10）---")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._read_index("请选择: ", {0, 1, 2})
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、已存在、过长或玩家数量已达上限(10)")
                else:
                    print(f"已创建玩家: {player.name}")
            else:
                raw = input("请输入要删除的玩家编号: ").strip()
                if raw.isdigit() and self.players.delete_player(int(raw)):
                    print("玩家已删除")
                else:
                    print("删除失败：玩家编号无效")

    def _set_board_style(self):
        print("1. 紧凑 compact  2. 标准 standard  3. 扩展 expanded")
        choice = self._read_index("请选择显示风格: ", {1, 2, 3})
        style = STYLE_OPTIONS[choice]
        if self.config.set_board_style(style):
            print(f"棋盘显示风格已切换为: {STYLE_NAMES[style]}")
        else:
            print("设置失败")

    def _clear_all_data(self):
        confirm = input("此操作将清空所有对局、玩家与配置数据，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("系统数据已清空并恢复默认设置")
