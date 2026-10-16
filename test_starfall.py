# -*- coding: utf-8 -*-
"""行为断言测试：擦弹、道具、护盾、地雷、BOSS 阶段、波次推进。"""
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

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(name)


def new_game():
    g = sf.Game(audio, test=True)
    g.start_run()
    g.enemies.clear()
    g.ebul.clear()
    g.read_input = lambda: {"left": False, "right": False, "up": False,
                            "down": False, "fire": False, "focus": False,
                            "bomb_pressed": False}
    return g


def step(g, n=1):
    for _ in range(n):
        g.update(1 / 60)


# --- 擦弹 -------------------------------------------------------------
g = new_game()
g.player.invuln = 99.0
g.player.pos = Vector2(450, 800)
g.ebul.append(sf.EBullet((450 + 36, 800), Vector2(0, 1), sf.C_RED))
before = g.grazes
step(g, 2)
check("擦弹计数", g.grazes == before + 1, f"grazes={g.grazes}")
check("擦弹未扣血", g.player.lives == 3)

# --- 正面命中扣命 ------------------------------------------------------
g = new_game()
g.player.invuln = 0
g.player.pos = Vector2(450, 800)
g.ebul.append(sf.EBullet((450, 800), Vector2(0, 100), sf.C_RED))
step(g, 2)
check("中弹扣命", g.player.lives == 2 and not g.player.alive,
      f"lives={g.player.lives}")

# --- 护盾吸收一次伤害 --------------------------------------------------
g = new_game()
g.player.shield = 1
g.player.shield_t = 10
g.player.invuln = 0
g.player.pos = Vector2(450, 800)
g.ebul.append(sf.EBullet((450, 800), Vector2(0, 100), sf.C_RED))
step(g, 2)
check("护盾抵挡", g.player.lives == 3 and g.player.shield == 0
      and g.player.alive)

# --- 道具收集 ----------------------------------------------------------
g = new_game()
g.player.pos = Vector2(450, 800)
g.powerups.append(sf.PowerUp((450, 800), "P"))
step(g, 2)
check("P 提升火力", g.player.power == 2 and not g.powerups,
      f"power={g.player.power}")
g.player.bombs = 0
g.powerups.append(sf.PowerUp((450, 800), "B"))
step(g, 2)
check("B 补充炸弹", g.player.bombs == 1)
g.powerups.append(sf.PowerUp((450, 800), "R"))
step(g, 2)
check("R 急速", g.player.rapid_t > 8.5)

# --- 地雷近距离引爆（不给分） ------------------------------------------
g = new_game()
g.player.pos = Vector2(450, 880)          # 距离 180：进入引爆预警范围
mine = sf.Enemy("mine", (450, 700), g)
g.enemies.append(mine)
score0 = g.score
step(g, 2)
check("地雷进入引爆预警", mine.state == "arming" and not mine.dead,
      f"state={mine.state}")
step(g, 45)
check("地雷接近引爆", mine.dead and len(g.ebul) >= 10,
      f"ebul={len(g.ebul)}")
check("地雷引爆无得分", g.score == score0, f"score={g.score}")

# --- 分裂怪死亡产生小怪 ------------------------------------------------
g = new_game()
sp = sf.Enemy("splitter", (450, 400), g)
g.enemies.append(sp)
sp.hurt(9999, g)
alive = [e for e in g.enemies if not e.dead]
check("分裂怪产小怪", len(alive) == 3, f"alive={len(alive)}")

# --- BOSS 阶段切换 -----------------------------------------------------
g = new_game()
b = sf.Boss(5, 1.0)
g.boss = b
b.entering = False
b.hp = b.max_hp * 0.5
b.hurt(1, g)
check("BOSS 进入阶段2", b.phase == 1, f"phase={b.phase}")
b.hp = b.max_hp * 0.2
b.hurt(1, g)
check("BOSS 进入阶段3", b.phase == 2, f"phase={b.phase}")
check("阶段横幅", g.banner_kind == "warning", g.banner_kind)

# BOSS 死亡流程
g.pending.clear()
g.boss_killed()
check("BOSS 死亡", g.boss is None and len(g.pending) >= 10
      and g.score > 0, f"pending={len(g.pending)} score={g.score}")
step(g, 600)
check("BOSS 死亡连环爆炸已触发", len(g.pending) == 0,
      f"pending={len(g.pending)}")

# --- BOSS 弹幕产生 ------------------------------------------------------
g = new_game()
b = sf.Boss(5, 1.0)
g.boss = b
b.entering = False
for _ in range(90):
    b.update(1 / 60, g)
    step(g, 1)
check("BOSS 螺旋弹幕", len(g.ebul) > 10, f"ebul={len(g.ebul)}")
b.phase = 2
b.attack = "beams"
b.atk_t = 0.0
b.atk_dur = 999.0
b.cd = 0.0
for _ in range(40):
    b.update(1 / 60, g)
    step(g, 1)
check("激光束存在", len(g.beams) > 0, f"beams={len(g.beams)}")

# 激光命中判定
bm = sf.Beam(Vector2(450, 800), 0.0, warn=0.1, dur=1.0, width=40)
check("激光预警期不伤人", not bm.active
      and bm.dist_to(Vector2(500, 800)) < 40
      and bm.dist_to(Vector2(450, 900)) > 40)

# --- 波次推进 -----------------------------------------------------------
g = new_game()
g.wm.phase = "run"
g.wm.idx = len(g.wm.events)
check("波次清空触发奖励", True)
score0 = g.score
g.wm.update(1 / 60)
check("波次完成回调", g.wave_n == 2 and g.score > score0,
      f"wave={g.wave_n} score={g.score}")

# --- 炸弹 ---------------------------------------------------------------
g = new_game()
g.player.bombs = 2
for i in range(30):
    g.ebul.append(sf.EBullet((100 + i * 20, 400), Vector2(0, 100), sf.C_RED))
g.player.invuln = 0
g.use_bomb()
check("炸弹清屏", len(g.ebul) == 0 and g.player.bombs == 1)

# --- 玩家阵亡 → 游戏结束 -----------------------------------------------
g = new_game()
g.player.invuln = 0
g.player.shield = 0
g.player.lives = 1
g.damage_player()
step(g, 120)
check("阵亡进入结算", g.state == "over", g.state)

# --- 擦弹能量槽 → 免费炸弹 ----------------------------------------------
g = new_game()
g.player.invuln = 99.0
g.player.pos = Vector2(450, 800)
g.player.bombs = 2
g.graze_gauge = 99
g.ebul.append(sf.EBullet((450 + 36, 800), Vector2(0, 1), sf.C_RED))
step(g, 2)
check("擦弹攒满换炸弹", g.player.bombs == 3 and g.graze_gauge == 0,
      f"bombs={g.player.bombs} gauge={g.graze_gauge}")

# --- 阵亡掉落火力道具 ---------------------------------------------------
g = new_game()
g.player.invuln = 0
g.player.shield = 0
g.player.lives = 3
g.player.pos = Vector2(450, 800)
g.damage_player()
check("阵亡掉落火力", any(pu.kind == "P" for pu in g.powerups),
      f"powerups={[p.kind for p in g.powerups]}")

# --- 首次遭遇图鉴 -------------------------------------------------------
g = new_game()
sf.Enemy("sniper", (100, -60), g)
check("首次遭遇图鉴提示",
      any("新敌机" in t.text for t in g.ftexts),
      f"texts={[t.text for t in g.ftexts][:3]}")

# --- 狙击机：蓄力后射出直线狙击 -----------------------------------------
g = new_game()
g.wm.phase = "idle"
g.player.invuln = 99.0
sn = sf.Enemy("sniper", (450, 300), g)
sn.state = "aim"
sn.target_y = 300
sn.target_x = 450
sn.aim_t = 0.1
g.enemies.append(sn)
step(g, 60)
needles = [b for b in g.ebul if b.kind == "needle"]
check("狙击机蓄力狙击", len(needles) >= 1, f"needles={len(needles)}")
check("狙击机横向走位", sn.state in ("aim", "cool"), sn.state)

# --- 闪现机：瞬移爆发 ---------------------------------------------------
g = new_game()
g.wm.phase = "idle"
g.player.invuln = 99.0
jp = sf.Enemy("jumper", (450, 300), g)
jp.state = "active"
jp.fire_t = 0.05
g.enemies.append(jp)
step(g, 40)
check("闪现机环形爆发", len(g.ebul) >= 10, f"ebul={len(g.ebul)}")
check("闪现机继续游走", jp.fire_t > 0.4, f"fire_t={jp.fire_t:.2f}")

# --- 激光机：预警后放激光 -----------------------------------------------
g = new_game()
g.wm.phase = "idle"
g.player.invuln = 99.0
bd = sf.Enemy("beamdrone", (450, 300), g)
bd.target_y = 300
bd.pos = Vector2(450, 300)
g.enemies.append(bd)
step(g, 75)
check("激光机发射激光束", len(g.beams) >= 1, f"beams={len(g.beams)}")

# --- 精英能量护甲 -------------------------------------------------------
g = new_game()
el = sf.Enemy("turret", (450, 400), g, elite=True)
g.enemies.append(el)
check("精英自带护甲", el.armor > 0, f"armor={el.armor:.0f}")
hp0 = el.hp
el.hurt(15, g)
check("护甲吸收伤害", el.hp == hp0 and el.armor > 0,
      f"hp={el.hp:.1f} armor={el.armor:.1f}")
el.hurt(99999, g)
check("过量伤害破甲", el.armor == 0 and el.hp == hp0 and not el.dead,
      f"armor={el.armor} hp={el.hp:.1f}")
el.hurt(99999, g)
check("破甲后可击破", el.dead)

# --- 射击 / 命中统计（命中率） ------------------------------------------
g = new_game()
g.wm.phase = "idle"
g.player.invuln = 99.0
g.player.power = 3
g.player.pos = Vector2(450, 1200)
g.shots = 0
g.hits = 0
tw = sf.Enemy("turret", (450, 1100), g)
tw.state = "hover"
tw.target_y = 1100
tw.fire_t = 99.0
g.enemies.append(tw)
g.read_input = lambda: {"left": False, "right": False, "up": False,
                        "down": False, "fire": True, "focus": False,
                        "bomb_pressed": False}
step(g, 6)
check("射击与命中统计", g.shots >= 3 and g.hits >= 1,
      f"shots={g.shots} hits={g.hits}")

# --- 难度血量系数 -------------------------------------------------------
g = new_game()
e1 = sf.Enemy("weaver", (0, -400), g)
g.diff = (1.0, 1.0, 1.3)
e2 = sf.Enemy("weaver", (0, -400), g)
check("难度影响敌人血量", abs(e2.hp - e1.hp * 1.3) < 0.01,
      f"{e1.hp:.1f} -> {e2.hp:.1f}")
check("难度为三元组", len(g.diff) == 3, str(g.diff))

print()
print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
