"""Command line entry point for the board game battle and statistics system."""
import os
import sys
import time

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data.analytics import AnalyticsCenter  # noqa: E402
from data.database import DatabaseManager  # noqa: E402
from game.gomoku import GomokuGame  # noqa: E402
from game.player import PlayerManager  # noqa: E402
from game.xiangqi import XiangqiGame  # noqa: E402
from utils.config import BOARD_STYLES, DATA_DIR, ConfigManager  # noqa: E402

MAIN_MENU = (
    "1. 开始新对局",
    "2. 继续对局",
    "3. 查看历史数据",
    "4. 数据分析中心",
    "5. 退出系统",
)
BATTLE_MENU = (
    "1. 五子棋",
    "2. 中国象棋",
    "3. 玩家管理",
    "4. 棋盘显示风格设置",
    "5. 清空系统数据",
    "0. 返回",
)
ANALYSIS_MENU = (
    "1. 玩家近7日对战频率排名",
    "2. 胜率统计",
    "3. 开局高频走法模式",
    "4. 开局热力图",
    "5. 导出分析结果(CSV)",
    "0. 返回",
)
GAME_TYPE_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_LABELS = {"ongoing": "进行中", "finished": "已结束"}
STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_ts(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class BoardGameApp:
    """Interactive menu-driven application."""

    def __init__(self, db_path=None, config_path=None, input_func=input, output_func=print):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or self.config.get_db_path())
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.ask = input_func
        self.out = output_func

    # ----- common input helpers -----
    def read_choice(self, prompt, low, high):
        while True:
            raw = self.ask(prompt).strip()
            if raw.isdigit() and low <= int(raw) <= high:
                return int(raw)
            self.out(f"输入错误，请输入 {low}-{high} 之间的数字选项。")

    def _names(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    # ----- main loop -----
    def run(self):
        try:
            self.report_unfinished()
            while True:
                self.out("")
                self.out("========== 棋类对战与数据统计系统 ==========")
                for line in MAIN_MENU:
                    self.out(line)
                choice = self.read_choice("请输入功能编号(1-5): ", 1, 5)
                if choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                else:
                    self.out("感谢使用，再见！")
                    break
        except (KeyboardInterrupt, EOFError):
            self.out("\n程序已中断，未完成的对局已自动保存。")
        finally:
            self.db.close()

    def report_unfinished(self):
        games = self.db.get_unfinished_games()
        if games:
            self.out(f"检测到 {len(games)} 局未完成对局，可在【继续对局】中恢复。")

    # ----- battle -----
    def start_new_battle(self):
        self.out("---------- 开始新对局 ----------")
        for line in BATTLE_MENU:
            self.out(line)
        choice = self.read_choice("请输入编号(0-5): ", 0, 5)
        if choice == 1:
            self._run_game(GomokuGame)
        elif choice == 2:
            self._run_game(XiangqiGame)
        elif choice == 3:
            self.manage_players()
        elif choice == 4:
            self.set_board_style()
        elif choice == 5:
            self.clear_all_data()

    def _run_game(self, game_cls):
        first = self.select_player("请选择第一位玩家（先手/执黑或执红）")
        if first is None:
            return
        second = self.select_player("请选择第二位玩家", exclude=first.player_id)
        if second is None:
            return
        game = game_cls(first, second, self.db, self.config)
        self._play(game)

    def _play(self, game):
        try:
            result = game.play(self.ask, self.out)
        except (KeyboardInterrupt, EOFError):
            game.suspend()
            raise
        if result == "suspended":
            self.out("对局已暂存，可在【继续对局】中恢复。")

    def select_player(self, title, exclude=None):
        while True:
            players = self.players.list_players()
            self.out(title)
            if not players:
                self.out("暂无玩家，请先新建玩家。")
            for idx, player in enumerate(players, 1):
                self.out(f"{idx}. {player.name} (ID: {player.player_id})")
            raw = self.ask("请输入玩家编号（0=新建玩家，b=返回）: ").strip().lower()
            if raw == "b":
                return None
            if raw == "0":
                created = self.create_player()
                if created is None:
                    continue
                selected = created
            elif raw.isdigit() and 1 <= int(raw) <= len(players):
                selected = players[int(raw) - 1]
            else:
                self.out("输入错误，请输入有效的玩家编号。")
                continue
            if exclude is not None and selected.player_id == exclude:
                self.out("两名玩家不能相同，请重新选择。")
                continue
            return selected

    def create_player(self):
        name = self.ask("请输入玩家名称(1-12个字符): ")
        player = self.players.create_player(name)
        if player is None:
            self.out("玩家创建失败（名称为空、过长、重复，或已达到玩家数量上限）。")
        else:
            self.out(f"玩家 {player.name} 创建成功，ID: {player.player_id}")
        return player

    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            self.out("暂无未完成对局。")
            return
        names = self._names()
        self.out("---------- 未完成对局 ----------")
        for idx, game in enumerate(games, 1):
            self.out(
                f"{idx}. [{GAME_TYPE_LABELS.get(game['game_type'], game['game_type'])}] "
                f"对局ID {game['game_id']} | "
                f"{names.get(game['player1_id'], '已删除玩家')} vs "
                f"{names.get(game['player2_id'], '已删除玩家')} | "
                f"已走 {game['total_moves']} 步 | 开始于 {format_ts(game['start_time'])}"
            )
        choice = self.read_choice("请选择要继续的对局编号(0返回): ", 0, len(games))
        if choice == 0:
            return
        record = games[choice - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            self.out("对局玩家已被删除，无法恢复。")
            return
        game_cls = GomokuGame if record["game_type"] == "gomoku" else XiangqiGame
        game = game_cls(player1, player2, self.db, self.config)
        try:
            restored = game.resume(record["game_id"], self.db.load_moves(record["game_id"]))
        except ValueError as exc:
            self.out(f"恢复失败: {exc}")
            return
        self.out(f"已恢复对局，共 {restored} 步。")
        self._play(game)

    def view_history(self):
        games = self.db.list_games()
        if not games:
            self.out("暂无历史对局记录。")
            return
        names = self._names()
        self.out("ID    类型        红/先手          黑/后手          开始时间             步数  胜者           状态")
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] else "-"
            self.out(
                f"{g['game_id']:<6}{GAME_TYPE_LABELS.get(g['game_type'], g['game_type']):<12}"
                f"{names.get(g['player1_id'], '已删除玩家'):<17}"
                f"{names.get(g['player2_id'], '已删除玩家'):<17}"
                f"{format_ts(g['start_time']):<21}{g['total_moves']:<6}"
                f"{winner:<15}{STATUS_LABELS.get(g['status'], g['status'])}"
            )
        raw = self.ask("输入对局ID查看详情（回车返回）: ").strip()
        if not raw.isdigit():
            return
        record = self.db.get_game(int(raw))
        if record is None:
            self.out("未找到该对局。")
            return
        winner = names.get(record["winner_id"], "-") if record["winner_id"] else (
            "和棋" if record["status"] == "finished" else "未结束"
        )
        self.out("---------- 对局详情 ----------")
        self.out(f"对局ID: {record['game_id']}")
        self.out(f"游戏类型: {GAME_TYPE_LABELS.get(record['game_type'], record['game_type'])}")
        self.out(f"玩家一(先手): {names.get(record['player1_id'], '已删除玩家')}")
        self.out(f"玩家二(后手): {names.get(record['player2_id'], '已删除玩家')}")
        self.out(f"开始时间: {format_ts(record['start_time'])}")
        self.out(f"结束时间: {format_ts(record['end_time'])}")
        self.out(f"总步数: {record['total_moves']}")
        self.out(f"胜者: {winner}")
        self.out(f"关键走法序列: {record['move_sequence'] or '无'}")
        self.out(f"状态: {STATUS_LABELS.get(record['status'], record['status'])}")

    # ----- system configuration -----
    def manage_players(self):
        while True:
            self.out("---------- 玩家管理 ----------")
            self.out("1. 新建玩家")
            self.out("2. 删除玩家")
            self.out("3. 查看玩家列表")
            self.out("0. 返回")
            choice = self.read_choice("请输入编号(0-3): ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self.create_player()
            elif choice == 2:
                players = self.players.list_players()
                for p in players:
                    self.out(f"ID: {p.player_id}  名称: {p.name}")
                raw = self.ask("请输入要删除的玩家ID（回车取消）: ").strip()
                if raw.isdigit():
                    if self.players.delete_player(int(raw)):
                        self.out("玩家已删除。")
                    else:
                        self.out("未找到该玩家。")
            else:
                players = self.players.list_players()
                if not players:
                    self.out("暂无玩家。")
                for p in players:
                    self.out(f"ID: {p.player_id}  名称: {p.name}")

    def set_board_style(self):
        self.out("当前棋盘风格: " + STYLE_LABELS.get(self.config.get_board_style(), "标准"))
        self.out("1. 紧凑(compact)  2. 标准(standard)  3. 扩展(expanded)")
        choice = self.read_choice("请选择风格(1-3): ", 1, 3)
        style = BOARD_STYLES[choice - 1]
        if self.config.set_board_style(style):
            self.out(f"棋盘风格已设置为: {STYLE_LABELS[style]}")
        else:
            self.out("设置失败。")

    def clear_all_data(self):
        self.out("警告：此操作将清空所有对局、玩家数据并恢复默认设置。")
        confirm = self.ask("请输入 YES 确认清空（其他输入取消）: ").strip()
        if confirm != "YES":
            self.out("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset()
        self.out("系统数据已清空，已恢复默认状态。")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            self.out("---------- 数据分析中心 ----------")
            for line in ANALYSIS_MENU:
                self.out(line)
            choice = self.read_choice("请输入编号(0-5): ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rates()
            elif choice == 3:
                self._show_sequences()
            elif choice == 4:
                self._show_heatmap()
            elif choice == 5:
                self._export_csv()

    def _choose_game_type(self):
        self.out("1. 五子棋  2. 中国象棋")
        return "gomoku" if self.read_choice("请选择游戏类型(1-2): ", 1, 2) == 1 else "xiangqi"

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            self.out("近7日暂无对战记录。")
            return
        self.out("排名  玩家            近7日对战次数")
        for rank, (name, count) in enumerate(ranking, 1):
            self.out(f"{rank:<6}{name:<16}{count}")

    def _show_win_rates(self):
        player = self.select_player("请选择要统计胜率的玩家")
        if player is None:
            return
        pid = player.player_id
        self.out(f"---------- {player.name} 胜率统计 ----------")
        self.out(f"总体胜率: {self.analytics.get_win_rate(pid):.2%}")
        self.out(f"五子棋胜率: {self.analytics.get_win_rate(pid, 'gomoku'):.2%}")
        self.out(f"中国象棋胜率: {self.analytics.get_win_rate(pid, 'xiangqi'):.2%}")
        weekly = self.analytics.get_win_rate_by_period(pid, "week")
        monthly = self.analytics.get_win_rate_by_period(pid, "month")
        self.out("按周:")
        for label, rate in weekly.items():
            self.out(f"  {label}: {rate:.2%}")
        self.out("按月:")
        for label, rate in monthly.items():
            self.out(f"  {label}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(pid)
        self.out("按对手等级(novice<5场, intermediate 5-19场, expert>=20场):")
        for level in ("novice", "intermediate", "expert"):
            if level in levels:
                self.out(f"  {level}: {levels[level]:.2%}")

    def _show_sequences(self):
        game_type = self._choose_game_type()
        patterns = self.analytics.get_frequent_sequences(
            game_type=game_type, length=3, min_support=2, max_position=10, top_k=10
        )
        if not patterns:
            self.out("暂无满足支持度的高频走法模式。")
            return
        self.out("高频开局走法模式（前10手，支持度>=2）:")
        for seq, support in patterns:
            self.out(f"  {' -> '.join(seq)}    支持度: {support}")

    def _show_heatmap(self):
        game_type = self._choose_game_type()
        self.out(self.analytics.generate_opening_heatmap(game_type=game_type, opening_moves=10))

    def _export_csv(self):
        self.out("1. 玩家近7日对战排名  2. 胜率统计  3. 高频走法模式")
        choice = self.read_choice("请选择导出内容(1-3): ", 1, 3)
        kind = {1: "ranking", 2: "win_rate", 3: "sequences"}[choice]
        default_path = os.path.join(DATA_DIR, "analysis_export.csv")
        path = self.ask(f"导出文件路径(回车默认 {default_path}): ").strip() or default_path
        try:
            self.analytics.export_csv(path, kind=kind)
            self.out(f"分析结果已导出至: {path}")
        except (OSError, ValueError) as exc:
            self.out(f"导出失败: {exc}")


def main():
    app = BoardGameApp()
    app.run()


if __name__ == "__main__":
    main()
