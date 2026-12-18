import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from game.recorder import BattleRecorder
from utils.config import ConfigManager, BOARD_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
EXPORT_DIR = "exports"


def fmt_time(ts):
    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(ts)))


class Lobby:
    """Main menu, configuration, history and analysis center of the application."""

    def __init__(self, config_manager=None, db_manager=None):
        self.config = config_manager or ConfigManager()
        self.db = db_manager or DatabaseManager(self.config.get("db_path", "battle_data.db"))
        self.players = PlayerManager(self.db, max_players=self.config.get("max_players", 20))
        self.analytics = AnalyticsCenter(self.db)
        self.active_game_id = None
        self.running = True

    # ---------- lifecycle ----------
    def run(self):
        self._show_startup_notice()
        try:
            while self.running:
                self._print_main_menu()
                choice = input("请输入功能编号: ").strip()
                self._dispatch_main(choice)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，正在保存系统状态...")
        finally:
            self._save_system_state()
            self.db.close()

    def _show_startup_notice(self):
        last_exit = self.db.get_state("last_exit_time")
        unfinished = self.db.get_state("unfinished_battle_id")
        if last_exit:
            try:
                print(f"上次退出时间：{fmt_time(float(last_exit))}")
            except ValueError:
                pass
        if unfinished:
            print(f"检测到上次未完成的对局(ID: {unfinished})，可通过“继续对局”恢复。")

    def _save_system_state(self):
        self.db.set_state("last_exit_time", str(time.time()))
        self.db.set_state("unfinished_battle_id", str(self.active_game_id) if self.active_game_id else "")

    def _print_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("（输入 S 进入系统配置）")

    def _dispatch_main(self, choice):
        actions = {
            "1": self.start_new_battle,
            "2": self.continue_battle,
            "3": self.view_history,
            "4": self.analysis_center,
        }
        if choice in actions:
            actions[choice]()
        elif choice == "5":
            self.running = False
            print("感谢使用，再见！")
        elif choice.lower() in ("s", "config"):
            self.system_config()
        else:
            print("输入无效，请输入 1-5 之间的数字（或 S 进入系统配置）。")

    # ---------- shared helpers ----------
    def _create_game(self, game_type, p1, p2):
        if game_type == "gomoku":
            return GomokuGame(p1, p2, self.db, self.config)
        return XiangqiGame(p1, p2, self.db, self.config)

    def _player_name(self, player_id):
        row = self.db.get_player(player_id)
        return row["name"] if row else f"{player_id}(已删除)"

    def _choose_player(self, title, exclude=None):
        candidates = [p for p in self.players.list_players() if p.player_id != exclude]
        if not candidates:
            print("没有可选玩家。")
            return None
        print(title)
        for i, p in enumerate(candidates, 1):
            print(f"  {i}. {p.name} ({p.player_id})")
        print("  0. 返回")
        while True:
            c = input("请输入玩家编号: ").strip()
            if c == "0":
                return None
            if c.isdigit() and 1 <= int(c) <= len(candidates):
                return candidates[int(c) - 1]
            print("输入无效，请输入列表中的编号。")

    def _play(self, game):
        try:
            result = game.run()
        except Exception as exc:
            print(f"对局因异常中断（{exc}），进度已保存，可通过“继续对局”恢复。")
            self.active_game_id = game.game_id
            return
        self.active_game_id = game.game_id if result == "suspended" else None

    # ---------- 2.1 main functions ----------
    def start_new_battle(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice == "1":
            game_type = "gomoku"
        elif choice == "2":
            game_type = "xiangqi"
        else:
            print("输入无效，请输入 0-2 之间的数字。")
            return
        if len(self.players.list_players()) < 2:
            print("玩家数量不足，请先在【系统配置 -> 玩家管理】中创建至少两名玩家。")
            return
        p1 = self._choose_player("请选择玩家1（五子棋黑子 / 象棋红方，先手）")
        if p1 is None:
            return
        p2 = self._choose_player("请选择玩家2（五子棋白子 / 象棋黑方）", exclude=p1.player_id)
        if p2 is None:
            return
        self._play(self._create_game(game_type, p1, p2))

    def continue_battle(self):
        games = self.db.get_all_games(status="ongoing")
        if not games:
            print("当前没有未完成的对局。")
            return
        print("未完成的对局：")
        for i, g in enumerate(games, 1):
            print(f"  {i}. [ID {g['game_id']}] {GAME_NAMES.get(g['game_type'], g['game_type'])} "
                  f"{self._player_name(g['player1_id'])} vs {self._player_name(g['player2_id'])} "
                  f"已走 {g['total_moves']} 步 开始于 {fmt_time(g['start_time'])}")
        print("  0. 返回")
        while True:
            c = input("请选择要继续的对局编号: ").strip()
            if c == "0":
                return
            if c.isdigit() and 1 <= int(c) <= len(games):
                record = games[int(c) - 1]
                break
            print("输入无效，请输入列表中的编号。")
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("该对局的玩家信息已被删除，无法恢复。")
            return
        game = self._create_game(record["game_type"], p1, p2)
        moves = BattleRecorder.parse_moves(record["move_sequence"])
        try:
            game.restore(record["game_id"], moves)
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复：{exc}")
            return
        print("对局已恢复。")
        self._play(game)

    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'状态':<6} "
              f"{'胜者':<12} {'步数':>4} {'开始时间':<19} {'结束时间':<19}")
        for g in games:
            winner = self._player_name(g["winner_id"]) if g["winner_id"] else "-"
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{self._player_name(g['player1_id']):<12} {self._player_name(g['player2_id']):<12} "
                  f"{STATUS_NAMES.get(g['status'], g['status']):<6} {winner:<12} {g['total_moves']:>4} "
                  f"{fmt_time(g['start_time']):<19} {fmt_time(g['end_time']):<19}")
        c = input("输入对局ID查看详情，直接回车返回: ").strip()
        if not c:
            return
        game = self.db.get_game(int(c)) if c.isdigit() else None
        if game is None:
            print("未找到该对局。")
            return
        print(f"对局 {game['game_id']} 详情：")
        print(f"  完整走法: {game['move_sequence'] or '-'}")
        print(f"  关键走法(前10步): {game['key_move_sequence'] or '-'}")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"  [{fmt_time(log['timestamp'])}] {log['operation']} {log['detail']}")

    # ---------- 2.6 analysis center ----------
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 近7天对战频率排行")
            print("2. 胜率统计（按游戏类型）")
            print("3. 胜率统计（按周/月）")
            print("4. 胜率统计（按对手水平）")
            print("5. 开局热力图与高频走法序列")
            print("6. 导出CSV")
            print("0. 返回主菜单")
            c = input("请输入功能编号: ").strip()
            if c == "0":
                return
            actions = {
                "1": self._show_activity_ranking,
                "2": self._show_win_rate,
                "3": self._show_period_win_rate,
                "4": self._show_opponent_win_rate,
                "5": self._show_heatmap,
                "6": self._export_data,
            }
            if c in actions:
                actions[c]()
            else:
                print("输入无效，请输入 0-6 之间的数字。")

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        now = time.time()
        print(f"统计窗口：{time.strftime('%Y-%m-%d', time.localtime(now - 7 * 86400))} "
              f"至 {time.strftime('%Y-%m-%d', time.localtime(now))}")
        print(f"{'排名':>4}  {'玩家':<20} {'近7天对局数':>10}")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4}  {name:<20} {count:>10}")
        if not ranking:
            print("暂无玩家数据。")

    def _show_win_rate(self):
        player = self._choose_player("请选择玩家")
        if player is None:
            return
        for label, gt in (("全部", None), ("五子棋", "gomoku"), ("中国象棋", "xiangqi")):
            wins, total = self.analytics.get_player_record(player.player_id, gt)
            rate = self.analytics.get_win_rate(player.player_id, gt)
            print(f"{label}: 胜率 {rate * 100:.2f}%  （{wins}胜 / {total}场）")

    def _show_period_win_rate(self):
        player = self._choose_player("请选择玩家")
        if player is None:
            return
        period = input("统计周期 1. 按周  2. 按月: ").strip()
        if period not in ("1", "2"):
            print("输入无效。")
            return
        period_type = "weekly" if period == "1" else "monthly"
        rows = self.analytics.get_win_rate_by_period(player.player_id, period_type)
        if not rows:
            print("暂无已结束的对局数据。")
            return
        for label, rate, total in rows:
            print(f"{label}: 胜率 {rate * 100:.2f}%  （{total}场）")

    def _show_opponent_win_rate(self):
        player = self._choose_player("请选择玩家")
        if player is None:
            return
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if not levels:
            print("暂无已结束的对局数据。")
            return
        names = {"strong": "强", "medium": "中", "weak": "弱", "unrated": "未评级"}
        for level, (rate, total) in sorted(levels.items()):
            print(f"对手水平 {names.get(level, level)}: 胜率 {rate * 100:.2f}%  （{total}场）")

    def _show_heatmap(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋")
        c = input("请输入编号: ").strip()
        if c not in ("1", "2"):
            print("输入无效。")
            return
        game_type = "gomoku" if c == "1" else "xiangqi"
        _, text = self.analytics.build_opening_heatmap(game_type)
        print(text)
        patterns = self.analytics.mine_sequence_patterns(game_type, min_support=2)
        print("高频走法序列（Top 10）：")
        if not patterns:
            print("  暂无满足最小支持度的序列。")
        for seq, support in patterns[:10]:
            print(f"  {seq}  (支持度 {support})")

    def _export_data(self):
        print("请选择导出内容：1. 近7天对战频率排行  2. 玩家胜率  3. 高频走法序列  0. 返回")
        c = input("请输入编号: ").strip()
        stamp = int(time.time())
        path = None
        if c == "1":
            ranking = self.analytics.get_activity_ranking(7)
            rows = [(rank, name, count) for rank, (name, count) in enumerate(ranking, 1)]
            desc = ("Player activity ranking (sliding 7-day window, RFM-style frequency).\n"
                    "Fields: rank = position in ranking; player_name = player display name; "
                    "battle_count_last_7_days = number of battles started in the window.")
            path = self.analytics.export_csv(
                os.path.join(EXPORT_DIR, f"activity_ranking_{stamp}.csv"), desc,
                ["rank", "player_name", "battle_count_last_7_days"], rows)
        elif c == "2":
            rows = []
            for p in self.players.list_players():
                for gt in (None, "gomoku", "xiangqi"):
                    wins, total = self.analytics.get_player_record(p.player_id, gt)
                    rate = wins / total if total else 0.0
                    rows.append((p.name, gt or "all", wins, total, round(rate, 4)))
            desc = ("Win rate statistics of each player.\n"
                    "Fields: player_name; game_type (all/gomoku/xiangqi); wins; games; win_rate (0-1).")
            path = self.analytics.export_csv(
                os.path.join(EXPORT_DIR, f"win_rate_{stamp}.csv"), desc,
                ["player_name", "game_type", "wins", "games", "win_rate"], rows)
        elif c == "3":
            rows = []
            for gt in ("gomoku", "xiangqi"):
                for seq, support in self.analytics.mine_sequence_patterns(gt):
                    rows.append((gt, seq, support))
            desc = ("Frequent ordered move subsequences in opening phases (first 12 moves, length 2-3).\n"
                    "Fields: game_type; sequence (moves joined by ' -> '); support (number of games).")
            path = self.analytics.export_csv(
                os.path.join(EXPORT_DIR, f"sequence_patterns_{stamp}.csv"), desc,
                ["game_type", "sequence", "support"], rows)
        elif c == "0":
            return
        else:
            print("输入无效。")
            return
        print(f"已导出到：{os.path.abspath(path)}")

    # ---------- 2.2 system configuration ----------
    def system_config(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 玩家管理")
            print("2. 棋盘显示样式")
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            c = input("请输入功能编号: ").strip()
            if c == "1":
                self._manage_players()
            elif c == "2":
                self._choose_board_style()
            elif c == "3":
                self._clear_all_data()
            elif c == "0":
                return
            else:
                print("输入无效，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"当前玩家（{len(players)}/{self.players.max_players}）：")
            for p in players:
                print(f"  {p.name} ({p.player_id})")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            c = input("请输入编号: ").strip()
            if c == "1":
                name = input("请输入玩家名称(1-20 个字符，不可重复): ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在，或已达到玩家数量上限。")
                else:
                    print(f"创建成功：{player.name} ({player.player_id})")
            elif c == "2":
                target = self._choose_player("请选择要删除的玩家")
                if target is not None and self.players.delete_player(target.player_id):
                    print(f"已删除玩家 {target.name}。")
            elif c == "0":
                return
            else:
                print("输入无效。")

    def _choose_board_style(self):
        current = self.config.get_board_style()
        print(f"当前棋盘样式：{STYLE_NAMES.get(current, current)}")
        print("1. 紧凑  2. 标准  3. 扩展  0. 返回")
        c = input("请输入编号: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if c in mapping and mapping[c] in BOARD_STYLES:
            self.config.set_board_style(mapping[c])
            print(f"棋盘样式已切换为：{STYLE_NAMES[mapping[c]]}")
        elif c != "0":
            print("输入无效。")

    def _clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局和统计数据，并恢复默认配置。")
        if input("请输入 YES 确认: ").strip() != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.active_game_id = None
        print("所有数据已清空，系统已恢复默认状态。")
