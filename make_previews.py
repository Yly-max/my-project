# -*- coding: utf-8 -*-
"""截取关键界面 PNG 以便检查视觉效果。"""
import os, sys, math
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.argv = ["x"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pygame
from pygame.math import Vector2
import starfall as sf

pygame.mixer.pre_init(sf.SR, -16, 2, 512)
pygame.init()
sf.build_sprites()
audio = sf.Audio()
OUT = os.path.dirname(os.path.abspath(__file__))


def shot(game, name, win=(600, 1067)):
    screen = pygame.display.set_mode(win)
    game.draw(screen, win)
    pygame.image.save(screen, os.path.join(OUT, name))
    print("saved", name)


# --- 标题 ---------------------------------------------------------------
g = sf.Game(audio, test=True)
for _ in range(120):
    g.update(1 / 60)
shot(g, "preview_title.png")

# --- 游戏进行中 ---------------------------------------------------------
g.start_run()
g.wave_n = 3
g.wm.start(3)                        # 第 3 波：炮台 + 疾风 + 俯冲编队
g.read_input = lambda: {"left": False, "right": False, "up": False,
                        "down": False, "fire": True, "focus": False,
                        "bomb_pressed": False}
for _ in range(420):                 # 7 秒：布满敌机/子弹/粒子
    g.update(1 / 60)
    g.player.invuln = 1.2            # 预览无敌，避免截到阵亡画面
g.player.invuln = 0.0
g.hurt_t = 0.0
g.banner("wave", "WAVE 03", "第 3 波 · 敌军来袭")   # 让横幅也在画面里
shot(g, "preview_play.png")

# --- BOSS 战 ------------------------------------------------------------
g.wave_n = 5
g.enemies.clear()
g.wm.start(5)
g.player.power = 5
for _ in range(420):
    g.update(1 / 60)
g.player.invuln = 5.0
for _ in range(60):
    g.update(1 / 60)
shot(g, "preview_boss.png")

# --- 新型敌机（狙击 / 闪现 / 激光） --------------------------------------
g3 = sf.Game(audio, test=True)
g3.start_run()
g3.read_input = lambda: {"left": False, "right": False, "up": False,
                         "down": False, "fire": True, "focus": False,
                         "bomb_pressed": False}
g3.wm.phase = "idle"
g3.enemies.clear()
g3.player.power = 4
g3.player.pos = Vector2(sf.W / 2, 1250)
sn = sf.Enemy("sniper", (170, 320), g3)
sn.state, sn.target_y, sn.target_x, sn.aim_t = "aim", 320, 170, 0.75
g3.enemies.append(sn)
jp = sf.Enemy("jumper", (720, 560), g3)
jp.state, jp.fire_t = "active", 0.55
g3.enemies.append(jp)
bd = sf.Enemy("beamdrone", (470, 240), g3)
bd.pos = Vector2(470, bd.target_y)
bd.fire_t = 0.6
g3.enemies.append(bd)
for _ in range(80):
    g3.update(1 / 60)
g3.player.invuln = 5.0
for _ in range(30):
    g3.update(1 / 60)
shot(g3, "preview_enemies.png")

# --- 暂停 ---------------------------------------------------------------
g.state = "pause"
shot(g, "preview_pause.png")

# --- 结算 ---------------------------------------------------------------
g.state = "over"
g.over_t = 1.0
shot(g, "preview_over.png")

# --- 帮助 ---------------------------------------------------------------
g2 = sf.Game(audio, test=True)
g2.state = "help"
shot(g2, "preview_help.png")
print("done")

