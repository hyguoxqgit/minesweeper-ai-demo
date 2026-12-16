"""扫雷界面层：pygame 渲染与鼠标 / 键盘交互。

本模块只读取 Game 的状态并绘制，不实现任何游戏规则；
规则全部位于 src/game 中，便于单独测试。
"""

import array
import io
import math
import os
import wave
from pathlib import Path

import pygame

from src.game import CellState, Game, GameState, PvpMatch, PvpWinner, ScoreStore

# ---------------- 难度与布局常量 ----------------
# (名称, 行, 列, 雷数)
DIFFICULTIES = (
    ("初级", 10, 10, 15),
    ("中级", 16, 16, 40),
    ("高级", 16, 30, 99),
)
DEFAULT_LEVEL = 0

CELL_SIZE_MAX = 40       # 单格最大边长（像素），大盘面会自动缩小
MAX_BOARD_WIDTH = 960    # 棋盘最大宽度，避免高级难度超出屏幕
MAX_BOARD_HEIGHT = 520   # 棋盘最大高度，保证窗口高度留在屏幕内
MARGIN = 12              # 窗口四周留白
HEADER_HEIGHT = 64       # 顶部状态栏高度
GAP = 10                 # 区块间距
DIFF_BAR_TOP_GAP = 8     # 状态栏与难度栏间距
DIFF_BUTTON_WIDTH = 84   # 难度按钮宽度
DIFF_BUTTON_HEIGHT = 30  # 难度按钮高度
DIFF_BUTTON_GAP = 8      # 难度按钮间距
FOOTER_HEIGHT = 46       # 底部两行提示区高度
FACE_SIZE = 48           # 笑脸按钮边长
DOUBLE_CLICK_MS = 350    # 双击判定阈值（毫秒）

# 配色
COLOR_BG = (237, 241, 246)
COLOR_PANEL = (255, 255, 255)
COLOR_BORDER = (211, 219, 229)
COLOR_TEXT = (31, 41, 55)
COLOR_MUTED = (122, 134, 150)
COLOR_COUNTER_BG = (32, 37, 45)
COLOR_COUNTER_TEXT = (255, 99, 99)

COLOR_COVERED = (175, 190, 206)
COLOR_COVERED_BORDER = (144, 161, 180)
COLOR_REVEALED = (231, 236, 242)
COLOR_MINE_BG = (244, 190, 190)
COLOR_MINE = (38, 42, 50)
COLOR_FLAG = (214, 60, 60)
COLOR_WRONG = (205, 48, 48)
COLOR_FACE = (255, 255, 255)
COLOR_WIN = (34, 139, 88)
COLOR_ACCENT = (59, 130, 246)
COLOR_OVERLAY = (20, 28, 40, 150)

PVP_GAP = 24             # PvP 双屏之间的间距
PVP_HEADER_HEIGHT = 56   # PvP 每侧顶部信息栏高度

# 配色：PvP 玩家区分色
COLOR_P1 = (59, 130, 246)       # 玩家 1 蓝色
COLOR_P2 = (220, 90, 90)        # 玩家 2 红色
COLOR_VICTORY = (34, 139, 88)   # 胜利横幅

NUMBER_COLORS = {
    1: (40, 96, 190),
    2: (46, 125, 82),
    3: (196, 72, 63),
    4: (88, 72, 152),
    5: (158, 96, 48),
    6: (88, 114, 146),
    7: (56, 60, 68),
    8: (118, 128, 140),
}


def _enable_dpi_awareness() -> None:
    """Windows 高 DPI 下按物理像素渲染，避免系统缩放把文字拉糊。

    非 Windows 或调用失败时静默跳过。
    """
    try:
        import ctypes
    except ImportError:
        return
    if not hasattr(ctypes, "windll"):
        return

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 按显示器 DPI 感知
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def _load_font(size: int, bold: bool = False, mono: bool = False) -> pygame.font.Font:
    """从系统字体文件加载字体。

    直接指定字体文件而不使用 SysFont：pygame 2.6 的 SysFont 在部分
    Windows 环境枚举字体注册表时会报错。中文优先微软雅黑 / 黑体。
    """
    font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if mono:
        candidates = ("consolab.ttf", "consola.ttf", "cour.ttf", "msyhbd.ttc", "msyh.ttc")
    elif bold:
        candidates = ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "arialbd.ttf", "arial.ttf")
    else:
        candidates = ("msyh.ttc", "simhei.ttf", "segoeui.ttf", "arial.ttf")

    for name in candidates:
        path = font_dir / name
        if path.exists():
            return pygame.font.Font(str(path), size)

    # 兜底：pygame 内置字体（无中文字形，仅保证不崩溃）
    return pygame.font.Font(None, size)


def _tone_wav(freq: float, duration_ms: int, volume: float = 0.3, rate: int = 22050) -> io.BytesIO:
    """合成一段带淡入淡出的正弦波 WAV，返回内存文件对象。"""
    frames = max(1, rate * duration_ms // 1000)
    fade = max(1, rate // 250)  # 约 4ms 的淡入淡出，避免爆音
    samples = array.array("h")
    for i in range(frames):
        envelope = min(1.0, i / fade, (frames - 1 - i) / fade)
        value = int(volume * 32767 * math.sin(2 * math.pi * freq * i / rate) * envelope)
        samples.append(value)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(samples.tobytes())
    buffer.seek(0)
    return buffer


class SoundKit:
    """合成并播放提示音；没有音频设备时自动静默，不影响游戏。"""

    def __init__(self) -> None:
        self.enabled = False
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            self.reveal = pygame.mixer.Sound(file=_tone_wav(880, 24, 0.16))
            self.flag = pygame.mixer.Sound(file=_tone_wav(620, 30, 0.18))
            self.win = pygame.mixer.Sound(file=_tone_wav(1318, 120, 0.22))
            self.lose = pygame.mixer.Sound(file=_tone_wav(196, 180, 0.25))
            self.enabled = True
        except (pygame.error, OSError, ValueError):
            self.enabled = False

    def play(self, name: str) -> None:
        """播放指定音效；未启用时静默。"""
        if self.enabled:
            getattr(self, name).play()


class Timer:
    """游戏计时器：首次揭开后开始，分出胜负时定格。"""

    def __init__(self) -> None:
        self._started_at: int | None = None
        self._stopped_at: int | None = None

    @property
    def running(self) -> bool:
        """是否正在计时。"""
        return self._started_at is not None and self._stopped_at is None

    def start(self, now_ms: int) -> None:
        """首次揭开时调用；重复调用不会重置起点。"""
        if self._started_at is None and self._stopped_at is None:
            self._started_at = now_ms

    def stop(self, now_ms: int) -> None:
        """游戏结束时定格时间。"""
        if self.running:
            self._stopped_at = now_ms

    def reset(self) -> None:
        """重开时清零。"""
        self._started_at = None
        self._stopped_at = None

    def seconds(self, now_ms: int) -> int:
        """已用秒数，上限 999（与三位数字显示匹配）。"""
        if self._started_at is None:
            return 0
        end = self._stopped_at if self._stopped_at is not None else now_ms
        return min(999, max(0, end - self._started_at) // 1000)


class MinesweeperUI:
    """扫雷主界面：持有 Game 与 Timer，负责事件分发和每帧绘制。"""

    def __init__(self, level: int = DEFAULT_LEVEL) -> None:
        _enable_dpi_awareness()
        pygame.init()
        self.clock = pygame.time.Clock()

        self.font_counter = _load_font(24, bold=True, mono=True)
        self.font_label = _load_font(12)
        self.font_number = _load_font(18, bold=True)
        self.font_hint = _load_font(14)
        self.font_small = _load_font(12)

        self.level = level
        self._apply_level()
        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("扫雷 - Python 课程作业")

        self.game = Game(self.rows, self.cols, self.mine_count)
        self.timer = Timer()
        self.sound = SoundKit()
        self.scores = ScoreStore()
        self.running = True

        self.show_scores = False            # 是否显示排行榜面板
        self._last_rank: int | None = None  # 本局胜利的排名，用于页脚文案
        self._last_click_cell: tuple[int, int] | None = None
        self._last_click_ms = 0

    # ---------------- 难度与布局 ----------------

    def _apply_level(self) -> None:
        """按当前难度计算棋盘尺寸、窗口尺寸等布局参数。"""
        self.level_name, self.rows, self.cols, self.mine_count = DIFFICULTIES[self.level]
        # 格子尽量大，同时保证棋盘不超出屏幕
        self.cell_size = min(
            CELL_SIZE_MAX,
            MAX_BOARD_WIDTH // self.cols,
            MAX_BOARD_HEIGHT // self.rows,
        )
        self.board_width = self.cols * self.cell_size
        self.board_height = self.rows * self.cell_size
        self.difficulty_top = MARGIN + HEADER_HEIGHT + DIFF_BAR_TOP_GAP
        self.board_top = self.difficulty_top + DIFF_BUTTON_HEIGHT + GAP
        self.width = MARGIN * 2 + self.board_width
        self.height = self.board_top + self.board_height + FOOTER_HEIGHT

    def set_difficulty(self, index: int) -> None:
        """切换难度：重算布局、重建窗口并重新开局。"""
        if not 0 <= index < len(DIFFICULTIES):
            return
        self.level = index
        self._apply_level()
        self.screen = pygame.display.set_mode((self.width, self.height))
        self.restart()

    def restart(self) -> None:
        """重新开一局：按当前难度重建棋盘并清零计时。"""
        self.game = Game(self.rows, self.cols, self.mine_count)
        self.timer.reset()
        self.show_scores = False
        self._last_rank = None
        self._last_click_cell = None

    # ---------------- 主循环 ----------------

    def run(self) -> None:
        """事件循环：60 FPS，全量重绘。"""
        while self.running:
            for event in pygame.event.get():
                self.handle_event(event)
            self.draw(pygame.time.get_ticks())
            pygame.display.flip()
            self.clock.tick(60)
        pygame.quit()

    def handle_event(self, event: pygame.event.Event) -> None:
        """处理退出、快捷键与鼠标点击。"""
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.show_scores:
                    self.show_scores = False
                else:
                    self.running = False
            elif event.key == pygame.K_r:
                self.restart()
            elif event.key == pygame.K_l:
                self.show_scores = not self.show_scores
            elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.set_difficulty(event.key - pygame.K_1)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                self._on_left_click(event.pos)
            elif event.button == 3:
                self._on_right_click(event.pos)

    # ---------------- 鼠标逻辑 ----------------

    def _on_left_click(self, pos: tuple[int, int]) -> None:
        """左键：关闭排行榜、难度按钮、笑脸重开、单击揭开、双击数字格展开。"""
        if self.show_scores:
            self.show_scores = False
            return

        if self._face_rect().collidepoint(pos):
            self.restart()
            return

        difficulty = self._difficulty_at(pos)
        if difficulty is not None:
            self.set_difficulty(difficulty)
            return

        cell = self._cell_at(pos)
        if cell is None:
            return

        now = pygame.time.get_ticks()
        is_double_click = (
            self._last_click_cell == cell
            and now - self._last_click_ms <= DOUBLE_CLICK_MS
        )

        if is_double_click:
            result = self.game.chord(*cell)
            self._last_click_cell = None
        else:
            result = self.game.reveal(*cell)
            self._last_click_cell = cell
            self._last_click_ms = now

        if self.game.state is GameState.PLAYING:
            self.timer.start(now)           # 首击后开始计时
        if self.game.is_over:
            self.timer.stop(now)            # 胜 / 负立即定格
            if self.game.state is GameState.WON:
                # 胜利时写入排行榜，记下本局名次供页脚展示
                self._last_rank = self.scores.add(self.level, self.timer.seconds(now))
            self.sound.play(
                "lose" if self.game.state is GameState.LOST else "win"
            )
        elif result.revealed:
            self.sound.play("reveal")

    def _on_right_click(self, pos: tuple[int, int]) -> None:
        """右键：在未揭开的格子上插旗 / 取消旗。"""
        if self.show_scores:
            return
        cell = self._cell_at(pos)
        if cell is None:
            return
        if self.game.toggle_flag(*cell):
            self.sound.play("flag")
            self._last_click_cell = None   # 插旗后避免把下一次左键误判为双击

    def _cell_at(self, pos: tuple[int, int]) -> tuple[int, int] | None:
        """像素坐标 -> (行, 列)；点击棋盘外返回 None。"""
        if not self._board_rect().collidepoint(pos):
            return None
        col = (pos[0] - MARGIN) // self.cell_size
        row = (pos[1] - self.board_top) // self.cell_size
        return row, col

    # ---------------- 区域计算 ----------------

    def _board_rect(self) -> pygame.Rect:
        return pygame.Rect(MARGIN, self.board_top, self.board_width, self.board_height)

    def _face_rect(self) -> pygame.Rect:
        """状态栏中间的重开按钮（笑脸）。"""
        return pygame.Rect(
            self.width // 2 - FACE_SIZE // 2,
            MARGIN + (HEADER_HEIGHT - FACE_SIZE) // 2,
            FACE_SIZE,
            FACE_SIZE,
        )

    def _difficulty_rects(self) -> list[pygame.Rect]:
        """难度选择栏的三个按钮，整体水平居中。"""
        total = (
            DIFF_BUTTON_WIDTH * len(DIFFICULTIES)
            + DIFF_BUTTON_GAP * (len(DIFFICULTIES) - 1)
        )
        left = (self.width - total) // 2
        return [
            pygame.Rect(
                left + index * (DIFF_BUTTON_WIDTH + DIFF_BUTTON_GAP),
                self.difficulty_top,
                DIFF_BUTTON_WIDTH,
                DIFF_BUTTON_HEIGHT,
            )
            for index in range(len(DIFFICULTIES))
        ]

    def _difficulty_at(self, pos: tuple[int, int]) -> int | None:
        """点击难度按钮时返回难度下标，否则返回 None。"""
        for index, rect in enumerate(self._difficulty_rects()):
            if rect.collidepoint(pos):
                return index
        return None

    # ---------------- 绘制 ----------------

    def draw(self, now_ms: int) -> None:
        """绘制整帧：背景、状态栏、难度栏、棋盘、底部提示、排行榜。"""
        self.screen.fill(COLOR_BG)
        self._draw_header(now_ms)
        self._draw_difficulty_bar()
        self._draw_board()
        self._draw_footer()
        if self.show_scores:
            self._draw_scores_overlay()

    def _draw_difficulty_bar(self) -> None:
        """难度选择栏：当前难度高亮，其余为白底描边按钮。"""
        for index, rect in enumerate(self._difficulty_rects()):
            active = index == self.level
            pygame.draw.rect(
                self.screen,
                COLOR_ACCENT if active else COLOR_PANEL,
                rect,
                border_radius=15,
            )
            if not active:
                pygame.draw.rect(
                    self.screen, COLOR_BORDER, rect, width=1, border_radius=15
                )
            text = self.font_small.render(
                f"{index + 1} {DIFFICULTIES[index][0]}",
                True,
                (255, 255, 255) if active else COLOR_MUTED,
            )
            self.screen.blit(text, text.get_rect(center=rect.center))

    def _draw_header(self, now_ms: int) -> None:
        """顶部状态栏：剩余雷数 / 重开笑脸 / 计时。"""
        panel = pygame.Rect(MARGIN, MARGIN, self.width - MARGIN * 2, HEADER_HEIGHT)
        pygame.draw.rect(self.screen, COLOR_PANEL, panel, border_radius=10)
        pygame.draw.rect(self.screen, COLOR_BORDER, panel, width=1, border_radius=10)

        box_w, box_h = 110, 52
        box_y = MARGIN + (HEADER_HEIGHT - box_h) // 2

        self._draw_counter(
            pygame.Rect(MARGIN + 10, box_y, box_w, box_h),
            "剩余雷数",
            self.game.remaining_mines,
        )
        self._draw_counter(
            pygame.Rect(self.width - MARGIN - 10 - box_w, box_y, box_w, box_h),
            "用时",
            self.timer.seconds(now_ms),
        )
        self._draw_face(self._face_rect())

    def _draw_counter(self, rect: pygame.Rect, label: str, value: int) -> None:
        """深色数字面板：上方小标签，下方三位补零数字。"""
        pygame.draw.rect(self.screen, COLOR_COUNTER_BG, rect, border_radius=8)

        label_surface = self.font_label.render(label, True, (158, 169, 184))
        self.screen.blit(label_surface, (rect.x + 10, rect.y + 6))

        # 负数显示为 -01 形式，保持三位宽度
        digits = self.font_counter.render(f"{value:03d}", True, COLOR_COUNTER_TEXT)
        self.screen.blit(digits, (rect.right - 10 - digits.get_width(), rect.y + 22))

    def _draw_face(self, rect: pygame.Rect) -> None:
        """笑脸按钮：进行中微笑、胜利戴墨镜、失败 X 眼。"""
        pygame.draw.rect(self.screen, COLOR_FACE, rect, border_radius=10)
        pygame.draw.rect(self.screen, COLOR_BORDER, rect, width=1, border_radius=10)

        cx, cy = rect.center
        eye_dx, eye_y = 9, -7

        if self.game.state is GameState.LOST:
            # X 形眼睛 + 向下的嘴
            for dx in (-eye_dx, eye_dx):
                pygame.draw.line(
                    self.screen, COLOR_TEXT,
                    (cx + dx - 3, eye_y + cy - 3), (cx + dx + 3, eye_y + cy + 3), 2,
                )
                pygame.draw.line(
                    self.screen, COLOR_TEXT,
                    (cx + dx - 3, eye_y + cy + 3), (cx + dx + 3, eye_y + cy - 3), 2,
                )
            pygame.draw.lines(
                self.screen, COLOR_TEXT, False,
                [(cx - 8, cy + 10), (cx, cy + 5), (cx + 8, cy + 10)], 2,
            )
        elif self.game.state is GameState.WON:
            # 墨镜 + 微笑
            pygame.draw.rect(
                self.screen, COLOR_TEXT, pygame.Rect(cx - 17, cy - 11, 14, 8), border_radius=3
            )
            pygame.draw.rect(
                self.screen, COLOR_TEXT, pygame.Rect(cx + 3, cy - 11, 14, 8), border_radius=3
            )
            pygame.draw.line(self.screen, COLOR_TEXT, (cx - 3, cy - 7), (cx + 3, cy - 7), 2)
            pygame.draw.lines(
                self.screen, COLOR_TEXT, False,
                [(cx - 9, cy + 6), (cx, cy + 10), (cx + 9, cy + 6)], 2,
            )
        else:
            # 圆点眼睛 + 微笑
            pygame.draw.circle(self.screen, COLOR_TEXT, (cx - eye_dx, cy + eye_y), 3)
            pygame.draw.circle(self.screen, COLOR_TEXT, (cx + eye_dx, cy + eye_y), 3)
            pygame.draw.lines(
                self.screen, COLOR_TEXT, False,
                [(cx - 9, cy + 6), (cx, cy + 10), (cx + 9, cy + 6)], 2,
            )

    def _draw_board(self) -> None:
        """逐格绘制棋盘。"""
        pygame.draw.rect(self.screen, (205, 213, 223), self._board_rect(), border_radius=8)

        for row in range(self.rows):
            for col in range(self.cols):
                rect = pygame.Rect(
                    MARGIN + col * self.cell_size + 1,
                    self.board_top + row * self.cell_size + 1,
                    self.cell_size - 2,
                    self.cell_size - 2,
                )
                self._draw_cell(rect, row, col)

    def _draw_cell(self, rect: pygame.Rect, row: int, col: int, game: Game | None = None) -> None:
        """按格子状态选择画法：揭开 / 旗子 / 未揭开 / 失败后的雷。

        game 默认 None 时使用 self.game（单人模式）；PvP 模式会传入对应玩家的 Game。
        """
        game = game or self.game
        cell = game.board.cell(row, col)
        lost = game.state is GameState.LOST

        # 失败后：所有地雷都要露出来（踩中的那颗用红底强调）
        if lost and cell.is_mine:
            bg = COLOR_MINE_BG if cell.state is CellState.REVEALED else COLOR_REVEALED
            pygame.draw.rect(self.screen, bg, rect, border_radius=4)
            self._draw_mine(rect)
            return

        if cell.state is CellState.REVEALED:
            pygame.draw.rect(self.screen, COLOR_REVEALED, rect, border_radius=4)
            if cell.adjacent > 0:
                text = self.font_number.render(
                    str(cell.adjacent), True, NUMBER_COLORS[cell.adjacent]
                )
                self.screen.blit(text, text.get_rect(center=rect.center))
            return

        # 未揭开 / 已插旗：凸起的灰色方块
        pygame.draw.rect(self.screen, COLOR_COVERED, rect, border_radius=4)
        pygame.draw.rect(self.screen, COLOR_COVERED_BORDER, rect, width=1, border_radius=4)
        pygame.draw.line(
            self.screen, (214, 224, 234),
            (rect.x + 2, rect.y + 2), (rect.right - 3, rect.y + 2),
        )

        if cell.state is CellState.FLAGGED:
            self._draw_flag(rect)
            # 失败后：插错位置的旗子打叉
            if lost and not cell.is_mine:
                pygame.draw.line(
                    self.screen, COLOR_WRONG,
                    (rect.x + 6, rect.y + 6), (rect.right - 6, rect.bottom - 6), 2,
                )
                pygame.draw.line(
                    self.screen, COLOR_WRONG,
                    (rect.right - 6, rect.y + 6), (rect.x + 6, rect.bottom - 6), 2,
                )

    def _draw_mine(self, rect: pygame.Rect) -> None:
        """画地雷：圆球 + 四个短刺 + 高光。"""
        cx, cy = rect.center
        radius = int(self.cell_size * 0.26)
        pygame.draw.circle(self.screen, COLOR_MINE, (cx, cy), radius)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            start = (cx + dx * radius, cy + dy * radius)
            end = (cx + dx * (radius + 5), cy + dy * (radius + 5))
            pygame.draw.line(self.screen, COLOR_MINE, start, end, 2)
        pygame.draw.circle(
            self.screen, (255, 255, 255),
            (cx - radius // 3, cy - radius // 3), max(2, radius // 3),
        )

    def _draw_flag(self, rect: pygame.Rect) -> None:
        """画旗子：旗杆 + 红色三角 + 底座。"""
        cx, cy = rect.center
        pygame.draw.line(self.screen, (96, 104, 118), (cx, cy + 10), (cx, cy - 10), 2)
        pygame.draw.polygon(
            self.screen, COLOR_FLAG,
            [(cx + 1, cy - 10), (cx + 1, cy - 1), (cx + 10, cy - 6)],
        )
        pygame.draw.rect(
            self.screen, (110, 118, 132), pygame.Rect(cx - 8, cy + 10, 16, 3)
        )

    def _draw_footer(self) -> None:
        """底部提示：结束时显示结果，进行中显示操作说明与当前难度。"""
        footer_top = self.board_top + self.board_height

        if self.game.state is GameState.WON:
            seconds = self.timer.seconds(pygame.time.get_ticks())
            if self._last_rank is None:
                record = "未进前 5"
            elif self._last_rank == 1:
                record = "新纪录"
            else:
                record = f"第 {self._last_rank} 名"
            message = f"胜利！{seconds} 秒 · {record} · 点击笑脸或按 R 再来一局"
            text = self.font_hint.render(message, True, COLOR_WIN)
            self.screen.blit(text, (self.width // 2 - text.get_width() // 2, footer_top + 13))
            return

        if self.game.state is GameState.LOST:
            message = "踩雷了，点击笑脸或按 R 重新开始"
            text = self.font_hint.render(message, True, COLOR_WRONG)
            self.screen.blit(text, (self.width // 2 - text.get_width() // 2, footer_top + 13))
            return

        lines = (
            f"{self.level_name} {self.rows}×{self.cols} / {self.mine_count} 雷 · 左键揭开 · 双击数字展开",
            "右键插旗 · 1/2/3 难度 · L 排行榜 · R 重开 · Esc 退出",
        )
        for index, line in enumerate(lines):
            text = self.font_small.render(line, True, COLOR_MUTED)
            self.screen.blit(
                text,
                (self.width // 2 - text.get_width() // 2, footer_top + 6 + index * 18),
            )

    def _draw_scores_overlay(self) -> None:
        """排行榜浮层：当前难度的前 5 名用时。"""
        veil = pygame.Surface((self.board_width, self.board_height), pygame.SRCALPHA)
        veil.fill(COLOR_OVERLAY)
        self.screen.blit(veil, (MARGIN, self.board_top))

        panel = pygame.Rect(0, 0, 260, 216)
        panel.center = self._board_rect().center
        pygame.draw.rect(self.screen, COLOR_PANEL, panel, border_radius=12)
        pygame.draw.rect(self.screen, COLOR_BORDER, panel, width=1, border_radius=12)

        title = self.font_hint.render(f"{self.level_name} · 前 5 名", True, COLOR_TEXT)
        self.screen.blit(title, (panel.centerx - title.get_width() // 2, panel.y + 14))

        entries = self.scores.top(self.level)
        if entries:
            for index, seconds in enumerate(entries):
                line = self.font_small.render(
                    f"{index + 1}.  {seconds:03d} 秒", True, COLOR_MUTED
                )
                self.screen.blit(line, (panel.x + 40, panel.y + 46 + index * 24))
        else:
            empty = self.font_small.render("暂无记录，赢一局试试", True, COLOR_MUTED)
            self.screen.blit(
                empty, (panel.centerx - empty.get_width() // 2, panel.y + 78)
            )

        hint = self.font_small.render("按 L 或点击任意处关闭", True, COLOR_MUTED)
        self.screen.blit(
            hint, (panel.centerx - hint.get_width() // 2, panel.bottom - 28)
        )


# ============================================================
# 双人竞速（PvP）模式
# ============================================================


class PvpUI:
    """双人竞速界面：左右分屏各持一个 Game，用同一 seed 保证雷图一致。

    输入路由：根据点击 x 坐标落在左半屏还是右半屏，分发到对应玩家。
    任一方结束时立即定格；顶部横幅宣布胜者。
    """

    def __init__(self, host: MinesweeperUI, level: int = DEFAULT_LEVEL) -> None:
        """复用 host 的字体、屏幕、声音；按当前难度创建 PvP 对局。"""
        self.host = host
        self.level = level
        self._apply_level()

        # 创建对局（内部已自动在中心首击，保证双方雷图一致）
        self.match = PvpMatch(self.rows, self.cols, self.mine_count)

        # 双方各持一个 Timer、独立的双击追踪
        self.t1 = Timer()
        self.t2 = Timer()
        self._last1: tuple[int, int] | None = None
        self._last2: tuple[int, int] | None = None
        self._last_ms = 0

        # 比分板：从 host.scores 读取当前难度的累计胜场
        self._sync_record()

    def _sync_record(self) -> None:
        """从 ScoreStore 同步当前难度的胜场记录。"""
        self.wins, self.losses = self.host.scores.pvp_record(self.level)

    def _apply_level(self) -> None:
        """按难度计算 PvP 窗口尺寸：左右双屏 + 中间间距。"""
        self.level_name, self.rows, self.cols, self.mine_count = DIFFICULTIES[self.level]
        # PvP 单格比单人小，保证双屏能塞进窗口
        self.cell_size = min(
            32,
            720 // self.cols,    # 单侧最大宽度 720
            520 // self.rows,
        )
        self.board_w = self.cols * self.cell_size
        self.board_h = self.rows * self.cell_size
        self.side_w = self.board_w + MARGIN * 2
        self.total_w = self.side_w * 2 + PVP_GAP
        self.header_top = MARGIN
        self.board_top = self.header_top + PVP_HEADER_HEIGHT + 10
        self.height = self.board_top + self.board_h + FOOTER_HEIGHT + MARGIN

    def restart(self) -> None:
        """重开本局（同 seed 重开）。"""
        self.match = PvpMatch(self.rows, self.cols, self.mine_count, self.match.seed)
        self.t1.reset()
        self.t2.reset()
        self._last1 = None
        self._last2 = None

    def set_difficulty(self, index: int) -> None:
        """切换难度：重算布局、创建新对局、同步比分板。"""
        if not 0 <= index < len(DIFFICULTIES) or index == self.level:
            return
        self.level = index
        self._apply_level()
        self.restart()
        self._sync_record()
        # 通知 host 调整窗口尺寸
        self.host.on_pvp_resized()

    # ---------------- 几何辅助 ----------------

    def _side_rects(self) -> tuple[pygame.Rect, pygame.Rect]:
        """左右两侧棋盘的外框矩形。"""
        left = pygame.Rect(MARGIN, self.board_top, self.board_w, self.board_h)
        right = pygame.Rect(
            MARGIN + self.side_w + PVP_GAP, self.board_top, self.board_w, self.board_h
        )
        return left, right

    def _player_at(self, pos: tuple[int, int]) -> int | None:
        """根据 x 坐标返回 1 或 2；落在棋盘外返回 None。"""
        left, right = self._side_rects()
        if left.collidepoint(pos):
            return 1
        if right.collidepoint(pos):
            return 2
        return None

    def _cell_in_side(
        self, pos: tuple[int, int], side: pygame.Rect
    ) -> tuple[int, int] | None:
        """换算某一侧棋盘内的像素坐标为 (row, col)。"""
        if not side.collidepoint(pos):
            return None
        col = (pos[0] - side.x) // self.cell_size
        row = (pos[1] - side.y) // self.cell_size
        return row, col

    # ---------------- 事件处理 ----------------

    def handle_event(self, event: pygame.event.Event) -> None:
        """PvP 模式下的事件路由。"""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_r:
                self.restart()
            elif event.key == pygame.K_ESCAPE:
                self.host.switch_to_menu()
            elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.set_difficulty(event.key - pygame.K_1)
            return

        if event.type != pygame.MOUSEBUTTONDOWN:
            return

        side = self._player_at(event.pos)
        if side is None:
            return

        left_rect, right_rect = self._side_rects()
        side_rect = left_rect if side == 1 else right_rect
        cell = self._cell_in_side(event.pos, side_rect)
        if cell is None:
            return

        now = pygame.time.get_ticks()
        game = self.match.p1 if side == 1 else self.match.p2
        timer = self.t1 if side == 1 else self.t2
        last_cell = self._last1 if side == 1 else self._last2

        if event.button == 1:
            is_double = (
                last_cell == cell and now - self._last_ms <= DOUBLE_CLICK_MS
            )
            if is_double:
                result = game.chord(*cell)
                if side == 1:
                    self._last1 = None
                else:
                    self._last2 = None
            else:
                result = game.reveal(*cell)
                if side == 1:
                    self._last1 = cell
                else:
                    self._last2 = cell
                self._last_ms = now

            # 计时器：玩家独立开始 / 结束
            if game.state is GameState.PLAYING:
                timer.start(now)
            if game.is_over:
                timer.stop(now)
                # 触发胜负判定
                self.match.evaluate()
                self.host.sound.play(
                    "lose" if game.state is GameState.LOST else "win"
                )
                # 比分板持久化
                if self.match.result is not None:
                    winner = 1 if self.match.result.winner.name == "PLAYER_1" else 2
                    self.host.scores.add_pvp(self.level, winner)
                    self._sync_record()
            elif result.revealed:
                self.host.sound.play("reveal")

        elif event.button == 3:
            if game.toggle_flag(*cell):
                self.host.sound.play("flag")
                if side == 1:
                    self._last1 = None
                else:
                    self._last2 = None

    # ---------------- 绘制 ----------------

    def draw(self, now_ms: int) -> None:
        """绘制整帧：背景、左右两侧棋盘与信息、底部横幅。"""
        host = self.host
        host.screen.fill(COLOR_BG)

        left, right = self._side_rects()

        # 左右两侧顶部信息栏
        self._draw_side_header(1, left, now_ms)
        self._draw_side_header(2, right, now_ms)

        # 左右棋盘
        self._draw_side_board(1, left, self.match.p1)
        self._draw_side_board(2, right, self.match.p2)

        # 中间分隔条
        mid_x = MARGIN + self.side_w + PVP_GAP // 2
        pygame.draw.line(
            host.screen, COLOR_BORDER, (mid_x, MARGIN), (mid_x, self.board_top + self.board_h), 2
        )

        # 底部结果横幅
        self._draw_footer_banner(now_ms)

    def _draw_side_header(
        self, player: int, side: pygame.Rect, now_ms: int
    ) -> None:
        """绘制某一侧顶部的玩家名、雷数、计时。"""
        host = self.host
        game = self.match.p1 if player == 1 else self.match.p2
        timer = self.t1 if player == 1 else self.t2
        color = COLOR_P1 if player == 1 else COLOR_P2

        panel = pygame.Rect(
            side.x - MARGIN, self.header_top, self.side_w, PVP_HEADER_HEIGHT
        )
        pygame.draw.rect(host.screen, COLOR_PANEL, panel, border_radius=10)
        pygame.draw.rect(host.screen, color, panel, width=2, border_radius=10)

        name = host.font_hint.render(f"玩家 {player}", True, color)
        host.screen.blit(name, (panel.x + 12, panel.y + 8))

        # 比分板：显示该玩家当前累计胜场
        wins = self.wins if player == 1 else self.losses
        losses = self.losses if player == 1 else self.wins
        record = host.font_small.render(
            f"战绩 {wins}:{losses}", True, COLOR_MUTED
        )
        host.screen.blit(record, (panel.x + 12, panel.y + 30))

        # 右侧：计时 + 难度
        time_text = host.font_counter.render(
            f"{timer.seconds(now_ms):03d}", True, COLOR_COUNTER_TEXT
        )
        host.screen.blit(time_text, (panel.right - 10 - time_text.get_width(), panel.y + 8))

        diff_text = host.font_small.render(
            f"{self.level_name} {self.rows}×{self.cols}", True, COLOR_MUTED
        )
        host.screen.blit(
            diff_text, (panel.right - 10 - diff_text.get_width(), panel.y + 30)
        )

    def _draw_side_board(self, player: int, side: pygame.Rect, game: Game) -> None:
        """绘制某一侧棋盘：逐格调用自身的 _draw_pvp_cell。"""
        host = self.host
        pygame.draw.rect(host.screen, (205, 213, 223), side, border_radius=8)

        for row in range(self.rows):
            for col in range(self.cols):
                rect = pygame.Rect(
                    side.x + col * self.cell_size + 1,
                    side.y + row * self.cell_size + 1,
                    self.cell_size - 2,
                    self.cell_size - 2,
                )
                self._draw_pvp_cell(rect, row, col, game)

    def _draw_pvp_cell(self, rect: pygame.Rect, row: int, col: int, game: Game) -> None:
        """PvP 模式的单元格绘制（不依赖 MinesweeperUI 实例）。"""
        host = self.host
        cell = game.board.cell(row, col)
        lost = game.state is GameState.LOST

        # 失败后：所有地雷都要露出来
        if lost and cell.is_mine:
            bg = COLOR_MINE_BG if cell.state is CellState.REVEALED else COLOR_REVEALED
            pygame.draw.rect(host.screen, bg, rect, border_radius=4)
            self._draw_pvp_mine(rect)
            return

        if cell.state is CellState.REVEALED:
            pygame.draw.rect(host.screen, COLOR_REVEALED, rect, border_radius=4)
            if cell.adjacent > 0:
                text = host.font_number.render(
                    str(cell.adjacent), True, NUMBER_COLORS[cell.adjacent]
                )
                host.screen.blit(text, text.get_rect(center=rect.center))
            return

        # 未揭开 / 已插旗
        pygame.draw.rect(host.screen, COLOR_COVERED, rect, border_radius=4)
        pygame.draw.rect(host.screen, COLOR_COVERED_BORDER, rect, width=1, border_radius=4)
        pygame.draw.line(
            host.screen, (214, 224, 234),
            (rect.x + 2, rect.y + 2), (rect.right - 3, rect.y + 2),
        )

        if cell.state is CellState.FLAGGED:
            self._draw_pvp_flag(rect)
            if lost and not cell.is_mine:
                pygame.draw.line(
                    host.screen, COLOR_WRONG,
                    (rect.x + 6, rect.y + 6), (rect.right - 6, rect.bottom - 6), 2,
                )
                pygame.draw.line(
                    host.screen, COLOR_WRONG,
                    (rect.right - 6, rect.y + 6), (rect.x + 6, rect.bottom - 6), 2,
                )

    def _draw_pvp_mine(self, rect: pygame.Rect) -> None:
        """PvP 绘制地雷。"""
        host = self.host
        cx, cy = rect.center
        radius = int(self.cell_size * 0.26)
        pygame.draw.circle(host.screen, COLOR_MINE, (cx, cy), radius)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            start = (cx + dx * radius, cy + dy * radius)
            end = (cx + dx * (radius + 4), cy + dy * (radius + 4))
            pygame.draw.line(host.screen, COLOR_MINE, start, end, 2)
        pygame.draw.circle(
            host.screen, (255, 255, 255),
            (cx - radius // 3, cy - radius // 3), max(2, radius // 3),
        )

    def _draw_pvp_flag(self, rect: pygame.Rect) -> None:
        """PvP 绘制旗子。"""
        host = self.host
        cx, cy = rect.center
        pygame.draw.line(host.screen, (96, 104, 118), (cx, cy + 10), (cx, cy - 10), 2)
        pygame.draw.polygon(
            host.screen, COLOR_FLAG,
            [(cx + 1, cy - 10), (cx + 1, cy - 1), (cx + 10, cy - 6)],
        )
        pygame.draw.rect(
            host.screen, (110, 118, 132), pygame.Rect(cx - 8, cy + 10, 16, 3)
        )

    def _draw_footer_banner(self, now_ms: int) -> None:
        """底部横幅：进行中显示操作说明；结束时显示胜者（带闪烁动画）。"""
        host = self.host
        banner_y = self.board_top + self.board_h + MARGIN

        if self.match.is_over:
            result = self.match.result
            if result.winner is PvpWinner.PLAYER_1:
                base_text = f"玩家 1 获胜！({result.reason})"
                base_color = COLOR_P1
            elif result.winner is PvpWinner.PLAYER_2:
                base_text = f"玩家 2 获胜！({result.reason})"
                base_color = COLOR_P2
            else:
                base_text = "平局！"
                base_color = COLOR_TEXT

            # 闪烁动画：每 400ms 切换颜色
            flash_on = (now_ms // 400) % 2 == 0
            color = base_color if flash_on else (255, 255, 255)

            text = host.font_hint.render(
                f"{base_text} · 按 R 再来一局 · 1/2/3 切难度", True, color
            )
            host.screen.blit(
                text, (host.screen.get_width() // 2 - text.get_width() // 2, banner_y)
            )
            return

        lines = (
            f"PvP {self.level_name} {self.rows}×{self.cols} · 同一雷图竞速 · 战绩 {self.wins}:{self.losses}",
            "左右两侧独立操作 · R 重开 · 1/2/3 切难度 · Esc 返回菜单",
        )
        for i, line in enumerate(lines):
            text = host.font_small.render(line, True, COLOR_MUTED)
            host.screen.blit(
                text, (host.screen.get_width() // 2 - text.get_width() // 2, banner_y + i * 18)
            )


# ============================================================
# 顶层 App 状态机（菜单 / 单人 / PvP）
# ============================================================


class App:
    """顶层应用：菜单 → 单人 / PvP 三种状态。"""

    STATE_MENU = "menu"
    STATE_SINGLE = "single"
    STATE_PVP = "pvp"
    STATE_TURN = "turn"
    STATE_COOP = "coop"
    STATE_NET = "net"  # 联机模式占位

    def __init__(self) -> None:
        _enable_dpi_awareness()
        pygame.init()
        self.clock = pygame.time.Clock()

        self.font_counter = _load_font(24, bold=True, mono=True)
        self.font_label = _load_font(12)
        self.font_number = _load_font(18, bold=True)
        self.font_hint = _load_font(14)
        self.font_small = _load_font(12)
        self.font_title = _load_font(28, bold=True)
        self.font_menu = _load_font(20, bold=True)

        self.sound = SoundKit()
        self.running = True

        self.state = self.STATE_MENU
        self.level = DEFAULT_LEVEL

        # 共享成绩存档：单人模式与 PvP 共用同一个 ScoreStore
        self.scores = ScoreStore()

        # 单局模式：直接复用现有 MinesweeperUI（但它自带窗口，我们要接管）
        # 为避免重复初始化，这里创建一个"宿主"对象，让 MinesweeperUI 与 PvpUI 共用
        self.host = self  # 让 PvpUI 通过 host 访问 screen / fonts / sound

        # 菜单尺寸（默认）
        self.width = 480
        self.height = 460
        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("扫雷 - Python 课程作业")

        # 单人模式实例（懒初始化）
        self.single: MinesweeperUI | None = None
        self.pvp: PvpUI | None = None
        self.shared = None  # SharedBoard 实例（轮流/合作模式）

    # ---------------- 状态切换 ----------------

    def switch_to_single(self) -> None:
        """切换到单人模式。"""
        self.state = self.STATE_SINGLE
        if self.single is None:
            # 复用 self 的 pygame.init() 结果，只创建 Game
            self.single = MinesweeperUI.__new__(MinesweeperUI)
            # 手动初始化必要字段
            self.single.host = self
            self.single.font_counter = self.font_counter
            self.single.font_label = self.font_label
            self.single.font_number = self.font_number
            self.single.font_hint = self.font_hint
            self.single.font_small = self.font_small
            self.single.sound = self.sound
            self.single.scores = self.scores  # 共享 ScoreStore
            self.single.running = True
            self.single.level = self.level
            self.single._apply_level()
            self.single.screen = self.screen  # 共用同一屏幕
            self.single.game = Game(self.single.rows, self.single.cols, self.single.mine_count)
            self.single.timer = Timer()
            self.single.show_scores = False
            self.single._last_rank = None
            self.single._last_click_cell = None
            self.single._last_click_ms = 0
        # 调整窗口尺寸
        pygame.display.set_mode((self.single.width, self.single.height))

    def switch_to_pvp(self) -> None:
        """切换到 PvP 模式。"""
        self.state = self.STATE_PVP
        if self.pvp is None:
            self.pvp = PvpUI(self, self.level)
        pygame.display.set_mode((self.pvp.total_w, self.pvp.height))

    def switch_to_shared(self, mode_state: str) -> None:
        """切换到轮流 / 合作模式（共享棋盘，复用单人布局）。"""
        from src.game import SharedBoard, SharedMode

        shared_mode = SharedMode.TURN_BASED if mode_state == self.STATE_TURN else SharedMode.COOP
        self.shared = SharedBoard(
            DIFFICULTIES[self.level][1],
            DIFFICULTIES[self.level][2],
            DIFFICULTIES[self.level][3],
            shared_mode,
        )
        # 复用 single 界面，但让它使用 shared 的 game
        if self.single is None:
            self.switch_to_single()
        self.single.game = self.shared.game
        self.single.timer.reset()
        # 轮流/合作模式需要额外空间显示模式提示
        extra_h = 24
        pygame.display.set_mode((self.single.width, self.single.height + extra_h))
        # 最后再设置状态，避免被 switch_to_single 覆盖
        self.state = mode_state

    def switch_to_net(self) -> None:
        """联机模式（占位：提示需要两台电脑）。"""
        self.state = self.STATE_NET
        pygame.display.set_mode((480, 360))

    def on_pvp_resized(self) -> None:
        """PvP 切换难度后调整窗口尺寸。"""
        if self.pvp is not None:
            pygame.display.set_mode((self.pvp.total_w, self.pvp.height))

    def switch_to_menu(self) -> None:
        """返回主菜单。"""
        self.state = self.STATE_MENU
        pygame.display.set_mode((self.width, self.height))

    # ---------------- 主循环 ----------------

    def run(self) -> None:
        """事件循环。"""
        while self.running:
            for event in pygame.event.get():
                self.handle_event(event)
            self.draw(pygame.time.get_ticks())
            pygame.display.flip()
            self.clock.tick(60)
        pygame.quit()

    def handle_event(self, event: pygame.event.Event) -> None:
        """按当前状态分发事件。"""
        if event.type == pygame.QUIT:
            self.running = False
            return

        if self.state == self.STATE_MENU:
            self._handle_menu_event(event)
        elif self.state == self.STATE_SINGLE and self.single is not None:
            self.single.handle_event(event)
            # 单人结束后 Esc 不退出程序，而是回菜单
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.switch_to_menu()
        elif self.state == self.STATE_PVP and self.pvp is not None:
            self.pvp.handle_event(event)
        elif self.state in (self.STATE_TURN, self.STATE_COOP):
            # 轮流/合作模式：复用 single 的事件处理，但点击要走 SharedBoard
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.switch_to_menu()
            elif self.shared is not None and not self.shared.is_over:
                self._handle_shared_click(event)
        elif self.state == self.STATE_NET:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.switch_to_menu()

    def _handle_shared_click(self, event: pygame.event.Event) -> None:
        """轮流/合作模式的鼠标点击路由到 SharedBoard。"""
        if event.type != pygame.MOUSEBUTTONDOWN:
            return
        # 根据当前玩家决定用谁的身份操作
        player = self.shared.current_player
        cell = self.single._cell_at(event.pos)
        if cell is None:
            return
        row, col = cell
        if event.button == 1:
            result = self.shared.reveal(player, row, col)
            if result.hit_mine or self.shared.is_over:
                self.host.sound.play("lose")
            elif result.revealed:
                self.host.sound.play("reveal")
        elif event.button == 3:
            if self.shared.toggle_flag(player, row, col):
                self.host.sound.play("flag")

    def _handle_menu_event(self, event: pygame.event.Event) -> None:
        """菜单按钮点击处理。"""
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        for index, rect in enumerate(self._menu_button_rects()):
            if rect.collidepoint(event.pos):
                if index == 0:
                    self.switch_to_single()
                elif index == 1:
                    self.switch_to_pvp()
                elif index == 2:
                    self.switch_to_shared(self.STATE_TURN)
                elif index == 3:
                    self.switch_to_shared(self.STATE_COOP)
                elif index == 4:
                    self.switch_to_net()
                return

    def _menu_button_rects(self) -> list[pygame.Rect]:
        """菜单五个按钮的矩形。"""
        w, h = 260, 44
        x = (self.width - w) // 2
        start_y = 110
        gap = 56
        return [
            pygame.Rect(x, start_y + i * gap, w, h)
            for i in range(5)
        ]

    # ---------------- 绘制 ----------------

    def draw(self, now_ms: int) -> None:
        """按状态绘制。"""
        if self.state == self.STATE_MENU:
            self._draw_menu()
        elif self.state == self.STATE_SINGLE and self.single is not None:
            self.single.draw(now_ms)
        elif self.state == self.STATE_PVP and self.pvp is not None:
            self.pvp.draw(now_ms)
        elif self.state in (self.STATE_TURN, self.STATE_COOP) and self.single is not None:
            # 轮流/合作模式：复用单人绘制，再叠加模式提示
            self.single.draw(now_ms)
            self._draw_shared_overlay(now_ms)
        elif self.state == self.STATE_NET:
            self._draw_net_placeholder()

    def _draw_shared_overlay(self, now_ms: int) -> None:
        """在轮流/合作模式棋盘上方叠加一行提示。"""
        if self.shared is None:
            return
        if self.state == self.STATE_TURN:
            text = f"轮流模式 · 当前轮到 玩家 {self.shared.current_player}"
            color = COLOR_P1 if self.shared.current_player == 1 else COLOR_P2
        else:
            text = "合作模式 · 两人共同清完即胜"
            color = COLOR_VICTORY

        if self.shared.is_over:
            result = self.shared.result
            text = f"{text} · 结果: {result.winner.value} ({result.reason})"

        hint = self.font_hint.render(text, True, color)
        # 放在棋盘正下方（覆盖 single 的第一行底部提示）
        self.screen.blit(
            hint, (self.screen.get_width() // 2 - hint.get_width() // 2, self.single.board_top + self.single.board_height + 2)
        )

    def _draw_net_placeholder(self) -> None:
        """联机模式占位提示。"""
        self.screen.fill(COLOR_BG)
        title = self.font_title.render("联机 PK", True, COLOR_TEXT)
        self.screen.blit(title, (self.width // 2 - title.get_width() // 2, 80))

        lines = (
            "需要两台电脑在同一局域网。",
            "一台运行 host，另一台运行 guest。",
            "本课程作业仅提供 socket 同步框架（netplay.py），",
            "未实现 IP 输入与完整联机 UI。",
            "",
            "按 Esc 返回菜单",
        )
        for i, line in enumerate(lines):
            text = self.font_small.render(line, True, COLOR_MUTED)
            self.screen.blit(
                text, (self.width // 2 - text.get_width() // 2, 160 + i * 24)
            )

    def _draw_menu(self) -> None:
        """主菜单：标题 + 五个模式按钮。"""
        self.screen.fill(COLOR_BG)

        title = self.font_title.render("扫雷 Minesweeper", True, COLOR_TEXT)
        self.screen.blit(title, (self.width // 2 - title.get_width() // 2, 40))

        subtitle = self.font_small.render("Python 课程作业", True, COLOR_MUTED)
        self.screen.blit(subtitle, (self.width // 2 - subtitle.get_width() // 2, 80))

        labels = (
            "单人模式",
            "双人竞速 (PvP)",
            "轮流对战",
            "合作解谜",
            "联机 PK (占位)",
        )
        colors = (COLOR_ACCENT, COLOR_P2, COLOR_P1, COLOR_VICTORY, COLOR_MUTED)
        for index, rect in enumerate(self._menu_button_rects()):
            pygame.draw.rect(self.screen, colors[index], rect, border_radius=10)
            text = self.font_menu.render(labels[index], True, (255, 255, 255))
            self.screen.blit(text, text.get_rect(center=rect.center))

        hint = self.font_small.render("点击按钮进入模式", True, COLOR_MUTED)
        self.screen.blit(hint, (self.width // 2 - hint.get_width() // 2, 430))

