#!/usr/bin/env python3
"""Generates the Boombaland wiki (/wiki/) from the game's own data. No number on these pages is typed by hand.

Sources (all read with `git show <REF>:<path>` from the BombWorld repo; nothing there is changed):
  Assets/_Project/Code/Menu/Services/MenuStringsEn.cs            every player-facing English string
  Assets/_Project/ScriptableObjects/Balance/SO_Balance_Default.asset  skill, power-up, enemy and boss numbers
  Assets/_Project/Code/Menu/Data/Economy/SO_ProgressionCatalog.asset  heroes (unlock, stars), gear, chests, keys, Lucky Chest
  Assets/_Project/Code/Menu/Data/Economy/SO_EconomyCatalog.asset      energy, coins, gems, daily login ladder
  Assets/_Project/Resources/SO_Achievements_Default.asset             achievements
  Assets/_Project/Resources/SO_CosmeticCatalog.asset                 the chests' avatar-frame pool (their stated % chance)
  Assets/_Project/ScriptableObjects/Campaign/SO_Campaign_Default.asset level order (by GUID -> .meta -> level asset)
  Assets/_Project/ScriptableObjects/Levels|CastleRoad/SO_Level_*.asset per-level goals, enemies, bosses, pickups, mechanics
  Assets/_Project/Code/Game/LevelStarTracker.cs                       the star-goal wording (hard-coded in C#)
  Assets/_Project/Code/Sim/PowerUps/PowerUpType.cs, ProgressionCatalog.cs (enums)
  Icons: Assets/_Project/Art/UI/{Portraits,Hud/Skills,Enemies,BossSkills,PowerUps,Gear,Chests,Achievements,Menu}/ (Git LFS)

Usage:  python3 -I tools/build_wiki.py            (BOMBWORLD=/path/to/BombWorld REF=<git ref> to override)
Writes: wiki/**/index.html, wiki/search.json, assets/wiki/*.png, and prints what it could not source.
Excluded on purpose: the epilogue / "teaser" story chapter, the credits roll and the final banner (no spoilers).
"""
import html
import json
import os
import re
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402  (the site's shared head / top bar / footer)
import level_maps  # noqa: E402  (the level grids, drawn from the level assets)

ROOT = build.ROOT
BW = build.BW
REF = build.REF  # one setting for both scripts (env REF=<git ref> overrides)
UNSOURCED = []
TPS = 60  # simulation ticks per second (Fixed.TicksPerSecond)


# ---------------------------------------------------------------- reading the game repo
def show(path, binary=False):
    out = subprocess.run(["git", "-C", BW, "show", f"{REF}:{path}"], capture_output=True, check=True).stdout
    return out if binary else out.decode("utf-8")


def lfs_bytes(path):
    data = show(path, binary=True)
    if data.startswith(b"version https://git-lfs"):
        data = subprocess.run(["git", "-C", BW, "lfs", "smudge"], input=data, capture_output=True, check=True).stdout
    return data


def ls(prefix):
    out = subprocess.run(["git", "-C", BW, "ls-tree", "-r", "--name-only", REF, prefix], capture_output=True, check=True)
    return out.stdout.decode().split()


def strings():
    src = show("Assets/_Project/Code/Menu/Services/MenuStringsEn.cs")
    out = {}
    lit = r'"(?:[^"\\]|\\.)*"'
    for m in re.finditer(r'\["([^"]+)"\]\s*=\s*((?:' + lit + r'\s*\+?\s*)+)[,\n]', src):
        parts = re.findall(lit, m.group(2))
        s = "".join(p[1:-1] for p in parts)
        s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda u: chr(int(u.group(1), 16)), s)
        s = s.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
        out[m.group(1)] = s
    return out


def field(text, name, default=None):
    m = re.search(r"^\s*" + re.escape(name) + r":[ \t]*(.*)$", text, re.M)
    if not m:
        if default is None:
            UNSOURCED.append(f"field {name} not found")
        return default
    v = m.group(1).strip()
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def raw(text, name):
    m = re.search(r"^\s*" + re.escape(name) + r":[ \t]*(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


def packed(hexstr):
    """Unity packs an int array as little-endian int32 hex."""
    b = bytes.fromhex(hexstr)
    return [struct.unpack("<i", b[i:i + 4])[0] for i in range(0, len(b), 4)]


def blocks(text, listname, firstkey):
    """The items of a YAML list `listname:` whose items start with `- firstkey:` (one level, scalar fields)."""
    m = re.search(r"^(\s*)" + re.escape(listname) + r":\s*\n", text, re.M)
    if not m:
        UNSOURCED.append(f"list {listname} not found")
        return []
    indent = m.group(1)
    body = text[m.end():]
    items, cur = [], None
    for line in body.splitlines():
        if not line.startswith(indent) or (line[len(indent):len(indent) + 1] not in ("-", " ") and line.strip()):
            break
        s = line[len(indent):]
        if s.startswith("- " + firstkey + ":"):
            cur = {}
            items.append(cur)
            s = "  " + s[2:]
        elif s.startswith("- "):
            break
        mm = re.match(r"\s+(\w+):\s*(.*)$", s)
        if mm and cur is not None and s.startswith("  ") and not s.startswith("   "):
            v = mm.group(2).strip()
            cur[mm.group(1)] = int(v) if re.fullmatch(r"-?\d+", v) else v
    return items


def enum(path, name):
    src = show(path)
    m = re.search(r"enum\s+" + name + r"\b[^{]*\{(.*?)\}", src, re.S)
    body = re.sub(r"//.*", "", m.group(1))
    out, nxt = {}, 0
    for item in [x.strip() for x in body.split(",") if x.strip()]:
        mm = re.fullmatch(r"(\w+)(?:\s*=\s*(\d+))?", item)
        if not mm:
            continue
        nxt = int(mm.group(2)) if mm.group(2) else nxt
        out[mm.group(1)] = nxt
        nxt += 1
    return out


# ---------------------------------------------------------------- formatting helpers
def esc(s):
    return html.escape(str(s))


def secs(ticks, places=1):
    v = ticks / TPS
    s = f"{v:.{places}f}".rstrip("0").rstrip(".")
    return s


def fill(s, *args):
    for i, a in enumerate(args):
        s = s.replace("{" + str(i) + "}", str(a))
    return s


def an(word):
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def table(head, rows, cls=""):
    th = "".join(f"<th scope=\"col\">{h}</th>" for h in head)
    # A "stack" table is too wide for a phone: each cell carries its column name, and site.css lays every row out as a
    # card below 700px (instead of squeezing eight columns into 358px or hiding them behind a sideways scroll).
    lab = (lambda i: f' data-label="{head[i]}"' if head[i] else "") if "stack" in cls.split() else (lambda i: "")
    trs = "".join("<tr>" + "".join(f"<td{lab(i)}>{c}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="t"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'


ICON_DIR = os.path.join(ROOT, "assets", "wiki")


def icon(src_path, name, size=96, alt="", cls="wiki-icon"):
    """Copies one in-game PNG (LFS) into assets/wiki at `size` px (longest side) and returns an <img>."""
    os.makedirs(ICON_DIR, exist_ok=True)
    dest = os.path.join(ICON_DIR, f"{name}.png")
    if not os.path.exists(dest):
        tmp = dest + ".src.png"
        with open(tmp, "wb") as f:
            f.write(lfs_bytes(src_path))
        subprocess.run(["sips", "-Z", str(size), "-s", "format", "png", tmp, "--out", dest], capture_output=True, check=True)
        os.remove(tmp)
    w = h = size
    try:
        out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", dest], capture_output=True).stdout.decode()
        w = int(re.search(r"pixelWidth: (\d+)", out).group(1))
        h = int(re.search(r"pixelHeight: (\d+)", out).group(1))
    except Exception:
        pass
    return f'<img class="{cls}" src="/assets/wiki/{name}.png" width="{w}" height="{h}" alt="{esc(alt)}" loading="lazy" decoding="async">'


# ---------------------------------------------------------------- load everything
S = strings()


def T(key, *args):
    if key not in S:
        UNSOURCED.append(f"string {key} missing")
        return f"[{key}]"
    return fill(S[key], *args)


BAL = show("Assets/_Project/ScriptableObjects/Balance/SO_Balance_Default.asset")
PROG = show("Assets/_Project/Code/Menu/Data/Economy/SO_ProgressionCatalog.asset")
ECO = show("Assets/_Project/Code/Menu/Data/Economy/SO_EconomyCatalog.asset")
ACH = show("Assets/_Project/Resources/SO_Achievements_Default.asset")
POWER = enum("Assets/_Project/Code/Sim/PowerUps/PowerUpType.cs", "PowerUpType")
SPECIAL = {v: k for k, v in enum("Assets/_Project/Code/Menu/Services/ProgressionCatalog.cs", "GearSpecial").items()}
HEROES = ["blom", "gusto", "frosta", "zappy", "ember", "banshee"]  # HeroId 1..6 (ProgressionCatalog.cs)
HERO_ID = {v: k.lower() for k, v in enum("Assets/_Project/Code/Menu/Services/ProgressionCatalog.cs", "HeroId").items()}
RARITIES = ["common", "uncommon", "rare", "epic", "legendary"]  # GearRarity 1..5, KeyKind 1..5

# levels, in campaign order
camp = show("Assets/_Project/ScriptableObjects/Campaign/SO_Campaign_Default.asset")
guids = re.findall(r"guid: ([0-9a-f]{32}), type: 2", camp)
level_paths = {}
for p in ls("Assets/_Project/ScriptableObjects/Levels") + ls("Assets/_Project/ScriptableObjects/CastleRoad"):
    if p.endswith(".asset.meta"):
        g = re.search(r"guid: ([0-9a-f]{32})", show(p)).group(1)
        level_paths[g] = p[:-5]
LEVELS = []
# Levels 26-50 (World 2) are in the game's files but not released: the wiki shows the released campaign only.
RELEASED_LEVELS = 25
for i, g in enumerate(guids[:RELEASED_LEVELS], 1):
    if g not in level_paths:
        UNSOURCED.append(f"level {i}: GUID {g} has no level asset")
        continue
    LEVELS.append((i, level_paths[g], show(level_paths[g])))

STAR_TEXT = {}
src_star = show("Assets/_Project/Code/Game/LevelStarTracker.cs")
GOAL_ENUM = enum("Assets/_Project/Code/Data/LevelStarGoal.cs", "LevelStarGoal")


def star_goal_text(goal, n):
    """The game's own line for a star goal (LevelStarGoalText.Describe): its string key, the English plural form for n
    (`_one` when n is 1, as PluralSuffix does for English), and n in its {0}. ReachScore writes n with thousands commas."""
    name = {v: k for k, v in GOAL_ENUM.items()}.get(goal)
    fn = src_star[src_star.index("class LevelStarGoalText"):]
    m = re.search(r"case LevelStarGoal\." + str(name) + r":\s*return ([^;]+);", fn)
    k = re.search(r'"(menu\.common\.star_goal_[a-z_]+)"', m.group(1)) if m else None
    if not k:
        UNSOURCED.append(f"star goal text for {name}")
        return str(name)
    key = k.group(1)
    if "PluralSuffix" in m.group(1) and n == 1 and key + "_one" in S:
        key += "_one"
    return T(key, f"{n:,}" if name == "ReachScore" else str(n))


def star_goals(a):
    """Star goals 27 Nov 2026: each of a level's three stars is a goal (LevelConfig: starGoalOne, starGoalTwo, starGoal)."""
    out = []
    for g, amt in (("starGoalOne", "starGoalOneAmount"), ("starGoalTwo", "starGoalTwoAmount"), ("starGoal", "starGoalAmount")):
        goal = field(a, g, 0)
        out.append(star_goal_text(goal, field(a, amt, 0)) if goal else "–")
    return out


# ---------------------------------------------------------------- pages
PAGES = []  # (slug, title, nav label)
SEARCH = []


def wiki_page(slug, title, intro, body, desc, clip=None):
    PAGES.append((slug, title))
    text = re.sub(r"<[^>]+>", " ", body)
    heads = re.findall(r"<h[23][^>]*>(.*?)</h[23]>", body)
    SEARCH.append({"t": title, "u": f"/wiki/{slug}/" if slug else "/wiki/",
                   "h": [re.sub(r"<[^>]+>", "", h) for h in heads],
                   "x": re.sub(r"\s+", " ", html.unescape(intro + " " + text))[:6000]})
    return (slug, title, intro, body, desc, clip)


def render_all(pages):
    nav_items = "".join(
        f'<li><a href="/wiki/{s + "/" if s else ""}"{{cur_{i}}}>{esc(t)}</a></li>' for i, (s, t, *_r) in enumerate(pages))
    for i, (slug, title, intro, body, desc, clip) in enumerate(pages):
        nav = nav_items
        for j in range(len(pages)):
            nav = nav.replace("{cur_" + str(j) + "}", ' aria-current="page"' if j == i else "")
        clip_html = build.clip_html(clip) if clip else ""
        content = f"""<main id="main" class="page wiki">
<div class="wiki-wrap">
<aside class="wiki-side">
<form class="wiki-search" role="search" action="/wiki/" onsubmit="return false">
<label for="wiki-q" class="sr-only">Search the wiki</label>
<input id="wiki-q" type="search" placeholder="Search the wiki" autocomplete="off">
<ul id="wiki-results" class="wiki-results" aria-live="polite"></ul>
</form>
<details class="wiki-nav" id="wiki-nav">
<summary>Wiki pages</summary>
<nav aria-label="Wiki"><ul>{nav}</ul></nav>
</details>
</aside>
<article class="prose wiki-body">
<p class="crumbs"><a href="/wiki/">Wiki</a>{(' › ' + esc(title)) if slug else ''}</p>
<h1>{esc(title)}</h1>
<p class="lede-left">{intro}</p>
{clip_html}
{body}
<p class="wiki-source">Every number on this page comes from the game's own data, read from the release build. Something wrong? Mail <a href="mailto:{build.MAIL}">{build.MAIL}</a>.</p>
</article>
</div>
</main>
"""
        path = f"/wiki/{slug}/" if slug else "/wiki/"
        crumbs = [{"@type": "ListItem", "position": 1, "name": "Boombaland", "item": build.SITE + "/"},
                  {"@type": "ListItem", "position": 2, "name": "Wiki", "item": build.SITE + "/wiki/"}]
        if slug:
            crumbs.append({"@type": "ListItem", "position": 3, "name": title, "item": build.SITE + path})
        build.page(path, content, f"{title} · Boombaland Wiki" if slug else "Boombaland Wiki", desc,
                   current="/wiki/", script=True, extra_script="/assets/wiki.js",
                   jsonld=[{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": crumbs}])


# ---------------------------------------------------------------- the Heroes screen's skill lines, as the game words them
# Ported from Data/HeroSkills.cs (HeroSkillResolver.Resolve, .Cooldown), Menu/Screens/HeroSkillLevelText.cs (Parts, Line,
# SecondsOf) and Menu/Screens/HeroesStarRules.cs (NowLine, NextLine); the words are MenuStringsEn's menu.heroes.stat_* keys.
def skill_row(hero, level):
    b = lambda n: field(BAL, n)  # noqa: E731
    top = b("skillTopLevel")
    lv = max(1, min(level, top))

    def lerp(one, last):  # HeroSkillResolver.Cooldown (Math.Round, MidpointRounding.AwayFromZero)
        v = (b(last) - b(one)) * (lv - 1) / (top - 1)
        r = int(abs(v) + 0.5) * (1 if v >= 0 else -1)
        return b(one) + r

    if hero == "blom":
        return {"cooldown": lerp("dashCooldownTicksAtLevelOne", "dashCooldownTicksAtTopLevel"),
                "dash": b("dashTilesAtLevelOne") + (1 if lv >= b("dashPlusOneFromLevel") else 0)}
    if hero == "gusto":
        return {"cooldown": lerp("gustCooldownTicksAtLevelOne", "gustCooldownTicksAtTopLevel"),
                "push": b("gustPushTilesAtLevelOne") + (lv >= b("gustPushPlusOneFromLevel")) + (lv >= b("gustPushPlusTwoFromLevel")),
                "width": b("gustConeWidthTiles") if lv >= b("gustConeFromLevel") else 1}
    if hero == "frosta":
        return {"cooldown": lerp("frostCooldownTicksAtLevelOne", "frostCooldownTicksAtTopLevel"),
                "radius": b("frostRadiusTilesAtLevelOne") + (1 if lv >= b("frostRadiusPlusOneFromLevel") else 0),
                "freeze": lerp("frostFreezeTicksAtLevelOne", "frostFreezeTicksAtTopLevel")}
    if hero == "zappy":
        return {"cooldown": lerp("stormCooldownTicksAtLevelOne", "stormCooldownTicksAtTopLevel"),
                "strikes": b("stormStrikesAtLevelOne") + (lv >= b("stormStrikesPlusOneFromLevel")) + (lv >= b("stormStrikesPlusTwoFromLevel")),
                "stun": lerp("stormStunTicksAtLevelOne", "stormStunTicksAtTopLevel")}
    if hero == "ember":
        return {"cooldown": lerp("emberCooldownTicksAtLevelOne", "emberCooldownTicksAtTopLevel"),
                "trail": lerp("emberTrailTicksAtLevelOne", "emberTrailTicksAtTopLevel"),
                "burn": lerp("emberBurnTicksAtLevelOne", "emberBurnTicksAtTopLevel")}
    return {"cooldown": lerp("phantomCooldownTicksAtLevelOne", "phantomCooldownTicksAtTopLevel"),
            "form": lerp("phantomFormTicksAtLevelOne", "phantomFormTicksAtTopLevel")}


def _sec(ticks):  # HeroSkillLevelText.SecondsOf: one decimal, "0.0"
    return f"{ticks / TPS:.1f}"


def skill_parts(hero, now, before, first):
    """HeroSkillLevelText.Parts: what this row names (all of it on a first row, else only what changed)."""
    parts = []

    def count(key, k):
        if first or now[k] != before[k]:
            parts.append(T(key, now[k]))

    def seconds(key, k):
        if first or now[k] != before[k]:
            parts.append(T(key, _sec(now[k])))

    if hero == "blom":
        count("menu.heroes.stat_dash", "dash")
    elif hero == "gusto":
        count("menu.heroes.stat_push", "push")
        if first or now["width"] != before["width"]:
            parts.append(T("menu.heroes.stat_cone" if now["width"] > 1 else "menu.heroes.stat_line"))
    elif hero == "frosta":
        count("menu.heroes.stat_radius", "radius")
        seconds("menu.heroes.stat_freeze", "freeze")
    elif hero == "zappy":
        count("menu.heroes.stat_strikes", "strikes")
        seconds("menu.heroes.stat_stun", "stun")
    elif hero == "ember":
        seconds("menu.heroes.stat_trail", "trail")
        seconds("menu.heroes.stat_burn", "burn")
    else:
        seconds("menu.heroes.stat_form", "form")
    seconds("menu.heroes.stat_cooldown", "cooldown")
    line = ""
    for i, w in enumerate(parts):
        line = w if i == 0 else T("menu.heroes.stat_join", line, w)
    return line


def star_lines(hero):
    """[(star, "Now: ...", "Next star: ...")] for every star, as the Heroes screen shows them."""
    top = field(BAL, "skillTopLevel")
    maxlvl = field(PROG, "_maxHeroLevel")
    out = []
    for star in range(1, top + 1):
        now = T("menu.heroes.skill_now", skill_parts(hero, skill_row(hero, star), None, True))
        if star + 1 <= top:
            nxt = T("menu.heroes.skill_next", skill_parts(hero, skill_row(hero, star + 1), skill_row(hero, star), False))
        else:
            nxt = T("menu.heroes.skill_next_top") if star >= maxlvl else ""
        out.append((star, now, nxt))
    return out


def hero_section():
    star_shards = packed(raw(PROG, "_heroLevelShards"))
    bosses = blocks(PROG, "_bosses", "_hero")
    by_hero = {HERO_ID[b["_hero"]]: b for b in bosses}
    trial, unlock, maxlvl = field(PROG, "_trialGames"), field(PROG, "_unlockShards"), field(PROG, "_maxHeroLevel")
    b = lambda n: field(BAL, n)  # noqa: E731
    cd = lambda p: f"{secs(b(p + 'CooldownTicksAtLevelOne'))} s → {secs(b(p + 'CooldownTicksAtTopLevel'))} s"  # noqa: E731
    stats = {
        "blom": [("Dash", f"{b('dashTilesAtLevelOne')} tiles; {b('dashTilesAtLevelOne') + 1} tiles from ★{b('dashPlusOneFromLevel')}"),
                 ("Cooldown ★1 → ★8", cd("dash"))],
        "gusto": [("Reach", f"{b('gustReachTiles')} tiles"),
                  ("Push", f"{b('gustPushTilesAtLevelOne')} tiles; {b('gustPushTilesAtLevelOne') + 1} from ★{b('gustPushPlusOneFromLevel')}; "
                           f"{b('gustPushTilesAtLevelOne') + 2} from ★{b('gustPushPlusTwoFromLevel')}"),
                  ("Shape", f"straight line; a {b('gustConeWidthTiles')}-tile-wide cone from ★{b('gustConeFromLevel')}"),
                  ("Cooldown ★1 → ★8", cd("gust"))],
        "frosta": [("Ring", f"{b('frostRadiusTilesAtLevelOne')} tiles; {b('frostRadiusTilesAtLevelOne') + 1} from ★{b('frostRadiusPlusOneFromLevel')}"),
                   ("Freeze ★1 → ★8", f"{secs(b('frostFreezeTicksAtLevelOne'), 2)} s → {secs(b('frostFreezeTicksAtTopLevel'), 2)} s "
                                      f"(bosses: {b('frostBossFreezePercent')}% of that)"),
                   ("Cooldown ★1 → ★8", cd("frost"))],
        "zappy": [("Range", f"{b('stormRangeTiles')} tiles"),
                  ("Strikes", f"{b('stormStrikesAtLevelOne')}; {b('stormStrikesAtLevelOne') + 1} from ★{b('stormStrikesPlusOneFromLevel')}; "
                              f"{b('stormStrikesAtLevelOne') + 2} from ★{b('stormStrikesPlusTwoFromLevel')}"),
                  ("Damage", f"{b('stormDamage')} per strike"),
                  ("Stun ★1 → ★8", f"{secs(b('stormStunTicksAtLevelOne'))} s → {secs(b('stormStunTicksAtTopLevel'))} s"),
                  ("Cooldown ★1 → ★8", cd("storm"))],
        "ember": [("Trail ★1 → ★8", f"{secs(b('emberTrailTicksAtLevelOne'))} s → {secs(b('emberTrailTicksAtTopLevel'))} s"),
                  ("Burn ★1 → ★8", f"{secs(b('emberBurnTicksAtLevelOne'))} s → {secs(b('emberBurnTicksAtTopLevel'))} s"),
                  ("Damage", f"{b('emberDamage')}"),
                  ("Cooldown ★1 → ★8", cd("ember"))],
        "banshee": [("Phantom Form ★1 → ★8", f"{secs(b('phantomFormTicksAtLevelOne'))} s → {secs(b('phantomFormTicksAtTopLevel'))} s"),
                    ("Cooldown ★1 → ★8", cd("phantom"))],
    }
    skill_icon = {"blom": "bomb_dash", "gusto": "gust", "frosta": "frost_ring", "zappy": "storm_call", "ember": "ember_trail",
                  "banshee": "phantom_form"}
    out = []
    for h in HEROES:
        name = T(f"menu.heroes.name_{h}")
        if h == "blom":
            how = "Blom is your first hero: you play as Blom from the start."
        elif h == "banshee":
            how = (f"Banshee is sold in the Shop: for {field(PROG, '_bansheeGems')} gems, or as an in-app purchase.")
        else:
            bb = by_hero[h]
            how = (f"Win Level {bb['_levelIndex'] + 1} to meet {name}. That first win gives {bb['_firstShards']} {name} portraits "
                   f"and starts a trial of {trial} games as {name}. Collect {unlock} portraits to unlock {name} for good.")
        rows = "".join(f"<tr><th scope=\"row\">{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in stats[h])
        out.append(f"""<section class="wiki-card" id="{h}">
<div class="wiki-card-head">{icon(f'Assets/_Project/Art/UI/Portraits/ui_icon_portrait_{h}.png', f'portrait-{h}', 160, name)}
<div><h2>{esc(name)}</h2>
<p class="from-game">In the game</p>
<p class="skill">{icon(f'Assets/_Project/Art/UI/Hud/Skills/skill_{skill_icon[h]}_ready.png', f'skill-{h}', 64, '', 'wiki-icon wiki-icon--sm')}
<strong>{esc(T(f'menu.heroes.skill_{h}'))}</strong>: {esc(T(f'menu.heroes.skill_{h}_text'))}</p></div></div>
<p class="from-game">In the game: the Heroes screen at each star</p>
{table(["Star", "Skill now", "What the next star adds"], [[f"★{st}", esc(nw), esc(nx)] for st, nw, nx in star_lines(h)], "stack")}
<p><strong>How to get {esc(name)}:</strong> {esc(how)}</p>
<p class="from-game">More detail (from the game's balance data)</p>
<div class="t"><table class="kv"><tbody>{rows}</tbody></table></div>
</section>""")
    stars = table(["Star", "Portraits needed"], [[f"★{i + 2}", n] for i, n in enumerate(star_shards)])
    body = "\n".join(out) + f"""
<h2 id="stars">Stars: making a hero stronger</h2>
<p>Text marked "In the game" is the game's own wording, word for word: the skill's description from the Heroes screen's (i)
and the "Now" and "Next star" lines under the skill. The numbers are worked out the way the game works them out.</p>
<p>Every hero goes from ★1 to ★{maxlvl}. A star costs portraits of that hero plus coins. Universal portraits stand in for
any hero's portraits. Each new star makes the skill stronger (the numbers above show ★1 and ★{maxlvl}).</p>
{stars}
<p>A boss level you have won before gives {by_hero['gusto']['_replayShards']} portraits each time you win it again.</p>"""
    return wiki_page("heroes", "Heroes", "Six heroes, six superpowers. Every hero drops bombs like Blom, plus one skill of their own.",
                     body, "Boombaland's six heroes: skills, numbers per star, and how to unlock each one.", clip="heroes")


def enemies_section():
    E = "Assets/_Project/Art/UI/Enemies/"
    roster_first = {}
    for n, path, a in LEVELS:
        m = re.search(r"cpuRoster:\n((?:\s+- tier: \d+\n(?:\s{4}\w+: .*\n)*)*)", a)
        if m:
            for t in re.findall(r"tier: (\d+)", m.group(1)):
                roster_first.setdefault(int(t), n)
    b = lambda n: field(BAL, n)  # noqa: E731
    rows = []
    for tier, key, img in [(1, "twig_scout", "enemy_01_twig_scout_portrait_02"), (2, "burr_bomber", "enemy_02_burr_bomber_portrait_02"),
                           (3, "tier_3", "enemy_03_bramble_lobber_portrait_02")]:
        skills = [S[k] for k in (f"menu.codex.{key}_skill_1", f"menu.codex.{key}_skill_2") if k in S]
        rows.append(f"""<section class="wiki-card" id="{key}"><div class="wiki-card-head">{icon(E + img + '.png', 'enemy-' + key, 128, T('menu.codex.' + key))}
<div><h3>{esc(T('menu.codex.' + key))}</h3><p>{esc(', '.join(skills))}.</p>
<p class="muted">{esc(T('menu.codex.first_level', roster_first.get(tier, '?')))}</p></div></div></section>""")
    boss_levels = [n for n, p, a in LEVELS if re.search(r"bossEntrance:\n\s+- ", a)]
    tg = T("menu.codex.thorn_guard")
    boss = f"""<section class="wiki-card" id="thorn-guard"><div class="wiki-card-head">{icon(E + 'enemy_04_thorn_guard_card_portrait_01.png', 'boss-thorn-guard', 160, tg)}
<div><h3>{esc(tg)}</h3><p>{esc(T('menu.codex.thorn_guard_body_any'))}</p>
<p>Fights you on Levels {', '.join(str(x) for x in boss_levels)}.</p></div></div>
<ul class="skills">
<li>{icon('Assets/_Project/Art/UI/BossSkills/boss_skill_04_thorn_guard_barrage_icon_01.png', 'boss-barrage', 64, '', 'wiki-icon wiki-icon--sm')} {esc(T('menu.codex.thorn_guard_skill_barrage'))}</li>
<li>{icon('Assets/_Project/Art/UI/BossSkills/boss_skill_04_thorn_guard_aimed_throw_icon_01.png', 'boss-throw', 64, '', 'wiki-icon wiki-icon--sm')} {esc(T('menu.codex.thorn_guard_skill_throw'))}</li>
<li>{icon('Assets/_Project/Art/UI/BossSkills/boss_skill_04_thorn_guard_ring_break_icon_01.png', 'boss-ring', 64, '', 'wiki-icon wiki-icon--sm')} {esc(T('menu.codex.thorn_guard_skill_ring'))}</li>
</ul>
{table(['', 'Level ' + str(boss_levels[0]), 'Levels ' + ', '.join(str(x) for x in boss_levels[1:])], [['Hits to win', b('endBossHealthHitsL4'), f"{b('endBossHealthHitsL8')}, then {b('endBossFuriousHealthHitsL8')} more when he gets furious"],
                                              ['Bombs in a barrage', b('bombBarrageBombsL4'), b('bombBarrageBombsL8')]])}
</section>"""
    others = []
    for key, img, body_key, stat in [
        ("archer", "enemy_05_archer_portrait_02", "archer_body_any", f"Takes {b('towerHitPoints')} hits. Range {b('archerRangeTiles')} tiles. An arrow takes {b('arrowDamage')} of your {b('maxHealth')} health."),
        ("airship", None, "airship_body", ""),
        ("shellback", "enemy_06_shellback_portrait_01", "shellback_body", f"Takes {b('shellbackHitPoints')} hits."),
        ("cobblewatch", "enemy_07_cobblewatch_portrait_01", "cobblewatch_body", f"A spear hit takes {b('cobblewatchHitDamage')} of your {b('maxHealth')} health.")]:
        im = icon(E + img + ".png", "enemy-" + key, 128, T("menu.codex." + key)) if img else ""
        others.append(f"""<section class="wiki-card" id="{key}"><div class="wiki-card-head">{im}<div><h3>{esc(T('menu.codex.' + key))}</h3>
<p>{esc(T('menu.codex.' + body_key, '', '', b('towerHitPoints')))}</p><p>{esc(stat)}</p></div></div></section>""")
    dmg = table(["Distance from the bomb", "0 tiles", "1", "2", "3", "4"], [["Damage"] + [b(f"damageAtDistance{i}") for i in range(5)]])
    body = f"""<h2 id="bombers">Bombers</h2>
<p>{esc(T('menu.codex.thorn_guard'))}'s bombers play by the same rules as you: they drop bombs, grab power-ups and can be blown up.</p>
{''.join(rows)}
<h2 id="bosses">The boss</h2>
{boss}
<h2 id="hazards">{esc(T('menu.codex.archer'))}, {esc(T('menu.codex.airship'))} and the castle guards</h2>
{''.join(others)}
<h2 id="damage">How much a blast hurts</h2>
<p>Everyone has {b('maxHealth')} health. The closer you stand to the bomb, the more it hurts:</p>
{dmg}"""
    return wiki_page("enemies", "Enemies and bosses", "Who you are up against in Green Lands and on Castle Road.", body,
                     "Boombaland enemies and bosses: the bombers, " + ", ".join(T("menu.codex." + k) for k in
                     ("thorn_guard", "archer", "airship", "shellback")) + " and " + T("menu.codex.cobblewatch") + ".",
                     clip="bosses")


POWER_KEYS = {  # PowerUpType name -> (codex string key, icon file stem)
    "ExtraBomb": ("extra_bomb", "power_up_01_extra_bomb_icon_01"), "FireUp": ("fire_up", "power_up_02_firepower_up_icon_01"),
    "Speed": ("speed", "power_up_03_speed_up_icon_01"), "Armor": ("armor", "power_up_04_armor_icon_01"),
    "Kick": ("kick", "power_up_05_kick_icon_01"), "Heart": ("heart", "power_up_06_heart_icon_01"),
    "ThunderBomb": ("thunder_bomb", "power_up_07_thunder_icon_02"), "IceBomb": ("ice_bomb", "power_up_08_ice_bomb_icon_01"),
    "FireBomb": ("fire_bomb", "power_up_09_fire_bomb_icon_01"), "HealthRegen": ("health_regen", "power_up_10_health_regen_icon_01"),
    "BombDown": ("bomb_down", "power_up_11_bomb_down_icon_01"), "FireDown": ("fire_down", "power_up_12_firepower_down_icon_01"),
    "SpeedDown": ("speed_down", "power_up_13_speed_down_icon_01"), "BrokenShield": ("broken_shield", "power_up_14_broken_shield_icon_01"),
    "RegenDown": ("regen_down", "power_up_15_regen_down_icon_01"), "SurpriseBox": ("surprise_box", "power_up_16_surprise_icon_01"),
}


def power_name(ptype):
    return T("menu.codex." + POWER_KEYS[ptype][0])


def powerups_section():
    b = lambda n: field(BAL, n)  # noqa: E731
    first = {}
    inv = {v: k for k, v in POWER.items()}
    for n, p, a in LEVELS:
        pool = raw(a, "pickupPool")
        if pool and pool != "[]":
            for code in bytes.fromhex(pool):
                first.setdefault(inv.get(code), n)
    extra = {
        "ExtraBomb": f"Start with {b('bombCapacityBase')}, up to {b('bombCapacityMax')}.",
        "FireUp": f"Blasts start at {b('blastRadiusBaseTiles')} tiles, up to {b('blastRadiusMaxTiles')}.",
        "Speed": f"+{b('speedPerPickupTilesPerSecond')} tiles a second each, from {b('baseMoveSpeedTilesPerSecond')} up to {b('maxMoveSpeedTilesPerSecond')}.",
        "Armor": f"Lasts {secs(b('armorDurationTicks'))} s.",
        "Heart": f"Heals {b('heartHealAmount')} health.",
        "HealthRegen": f"Heals {b('healthRegenHealPerPulse')} health every {secs(b('healthRegenPulseIntervalTicks'))} s for {secs(b('healthRegenDurationTicks'))} s.",
        "RegenDown": f"Blocks healing for {secs(b('regenDownHealBlockTicks'))} s.",
        "IceBomb": f"Ice lasts {secs(b('iceTileDurationTicks'))} s.",
    }
    good, bad = [], []
    for ptype, (key, img) in POWER_KEYS.items():
        eff = S.get(f"menu.codex.{key}_effect", "")
        row = [icon(f"Assets/_Project/Art/UI/PowerUps/{img}.png", "pu-" + key, 64, ""),
               f"<strong>{esc(power_name(ptype))}</strong>", esc(" ".join(x for x in [eff, extra.get(ptype, "")] if x)),
               str(first.get(ptype, "–"))]
        if not eff and ptype not in extra:
            UNSOURCED.append(f"power-up {ptype}: no effect text")
        (bad if "Avoid it" in eff or ptype == "RegenDown" else good).append(row)
    head = ["", "Power-up", "What it does", "First level"]
    body = f"""<p>A crate you blow up has a {b('powerUpDropChancePercent')}% chance to drop a power-up. It vanishes after
{secs(b('powerUpDespawnTicks'))} s if nobody takes it. Each level has its own list of power-ups that can drop there.</p>
<h2 id="good">Good power-ups</h2>
{table(head, good, 'icons')}
<h2 id="bad">Power-downs: avoid these</h2>
{table(head, bad, 'icons')}
<h2 id="bombs">Bombs</h2>
<p>A bomb goes off {secs(b('fuseDurationTicks'))} seconds after you drop it. A bomb caught in a blast goes off too, so
one bomb can start a chain.</p>
<p class="muted">"–" in the First level column: this one is not on any campaign level's drop list in version 1.0.</p>"""
    return wiki_page("power-ups", "Power-ups", "What drops out of crates, what it does, and where you first find it.", body,
                     "Every Boombaland power-up and power-down with its effect and the level it first drops on.", clip="powerups")


VERSION_NEW_GEAR = "1.0.11"  # the release that brought the Armor slot, Epic II / III and merge 4 (gear pace 1204)


def gear_section():
    caps = packed(raw(PROG, "_gearLevelCaps"))  # Common .. Legendary
    epic_caps = packed(raw(PROG, "_epicTierCaps"))  # Epic II, Epic III
    steps = packed(raw(PROG, "_epicStepInputs"))  # identical plain Epics on top: Epic -> II, II -> III, III -> Legendary
    merge = field(PROG, "_mergeInputs")
    any_look = field(PROG, "_anyLookMergeMaxRarity")
    coins = packed(raw(PROG, "_gearLevelCoins"))  # entry i: the coins for Lv i + 2
    leaves = packed(raw(PROG, "_gearLevelLeaves"))
    specials = blocks(PROG, "_gearSpecials", "_slot")
    slots = {1: "boots", 2: "gloves", 3: "helmet", 4: "armor"}  # GearSlot (ProgressionCatalog.cs)
    R = lambda r: T("menu.gear.rarity_" + r)  # noqa: E731
    rows = []
    for sp in specials:
        name = SPECIAL[sp["_special"]]
        key = re.sub(r"(?<!^)([A-Z])", r"_\1", name).lower()
        vals = packed(str(sp["_values"]))

        def fmt(v):
            if name == "QuickEscape":
                return fill(T("menu.gear.special_value_seconds"), f"{v / TPS:.2f}")
            if name == "Forager":
                return fill(T("menu.gear.special_value_points"), v)
            if name == "SecondWind":
                return fill(T("menu.gear.special_value_health"), v)
            return fill(T("menu.gear.special_value_percent"), v)
        extra = (field(PROG, "_piercingBlastSoftBlocks") if name == "CrateCrusher"
                 else secs(field(PROG, "_earlyBirdCpuWaitTicks")) if name == "EarlyBird" else "")
        text = T(f"menu.gear.special_{key}", "X", "", extra).replace(" X", "").replace("X ", "").strip()
        look = sp["_look"]
        slot = slots[sp["_slot"]]
        # The Armor icons in the game are placeholders until the real art lands: no picture rather than a placeholder.
        ic = "" if slot == "armor" else icon(f"Assets/_Project/Art/UI/Gear/ui_gear_{look}_legendary.png", "gear-" + look, 64, "")
        rows.append([ic, f"<strong>{esc(T('menu.gear.look_' + look))}</strong><br>{esc(T('menu.gear.slot_' + slot))}",
                     esc(text.rstrip(':').strip())] + [esc(fmt(v)) for v in vals])
    rar = [esc(R(r)) for r in RARITIES]

    # What a slot's level gives (ProgressionCatalog.BonusesOf; worded as GearStatFormat words it).
    sub = 1200  # Fixed.SubunitsPerTile: one subunit/tick is TPS / 1200 tiles a second
    speed_step = f"{TPS / sub:.2f}"
    boots = packed(raw(PROG, "_bootsSpeedLevels"))
    g_num, g_den = field(PROG, "_glovesFuseTicksNumerator"), field(PROG, "_glovesFuseLevelsDenominator")
    g_range, g_bombs = packed(raw(PROG, "_glovesRangeLevels")), packed(raw(PROG, "_glovesBombLevels"))
    h1, hper = field(PROG, "_helmetRechargeTicksAtLevel1"), field(PROG, "_helmetRechargeTicksPerLevel")
    armor = packed(raw(PROG, "_armorShieldLevels"))
    top = caps[-1]
    lv = lambda xs: ", ".join(f"Lv {x}" for x in xs)  # noqa: E731
    first_fuse = next(L for L in range(1, top + 1) if L * g_num // g_den > 0)
    slot_rows = [
        [f"<strong>{esc(T('menu.gear.slot_helmet'))}</strong>",
         f"A shield that absorbs 1 blast, then comes back after {secs(h1)} s at Lv 1.",
         f"The shield comes back {secs(hper, 2)} s sooner each level: {secs(h1 - hper * (top - 1))} s at Lv {top}."],
        [f"<strong>{esc(T('menu.gear.slot_armor'))}</strong> <span class=\"muted\">(new in {VERSION_NEW_GEAR})</span>",
         "Shields at the start of a level. A starting shield absorbs a hit and stays until it does.",
         " and ".join(f"+1 starting shield at Lv {x}" for x in armor) + f" ({len(armor)} at Lv {armor[-1]})."],
        [f"<strong>{esc(T('menu.gear.slot_gloves'))}</strong>",
         "Your bombs: a shorter fuse, more range, more bombs.",
         f"The fuse gets a little shorter every {g_den // g_num} levels, from Lv {first_fuse}: "
         f"{secs(top * g_num // g_den, 2)} s shorter at Lv {top}. +1 blast range at {lv(g_range)}. +1 bomb at {lv(g_bombs)}."],
        [f"<strong>{esc(T('menu.gear.slot_boots'))}</strong>",
         "Speed.",
         f"+{speed_step} tiles a second at {lv(boots)} (+{TPS * len(boots) / sub:.2f} at Lv {boots[-1]})."],
    ]

    # The level-up cost table, levels with the same price grouped.
    cost_rows, i = [], 0
    while i < len(coins):
        j = i
        while j + 1 < len(coins) and coins[j + 1] == coins[i] and leaves[j + 1] == leaves[i]:
            j += 1
        span = f"Lv {i + 2}" if i == j else f"Lv {i + 2} to {j + 2}"
        cost_rows.append([span, f"{coins[i]:,}", str(leaves[i])])
        i = j + 1
    cap_list = [(R("common"), caps[0]), (R("uncommon"), caps[1]), (R("rare"), caps[2]), (R("epic"), caps[3]),
                (R("epic_2"), epic_caps[0]), (R("epic_3"), epic_caps[1]), (R("legendary"), caps[4])]
    cap_rows = [[esc(n), f"Lv {c}", f"{sum(coins[:c - 1]):,}", f"{sum(leaves[:c - 1]):,}"] for n, c in cap_list]

    # Merging: the forge's count per step (ProgressionCatalog.MergeInputsFor).
    merge_rows = []
    for k in range(3):
        merge_rows.append([f"{esc(R(RARITIES[k]))} → {esc(R(RARITIES[k + 1]))}", str(merge),
                           "any looks of one slot (the first piece you pick sets the look)" if k + 1 <= any_look
                           else "identical: same slot, look and rarity"])
    step_names = [(R("epic"), R("epic_2")), (R("epic_2"), R("epic_3")), (R("epic_3"), R("legendary"))]
    for (a, b), n in zip(step_names, steps):
        merge_rows.append([f"{esc(a)} → {esc(b)}", str(1 + n),
                           f"the {esc(a)} piece + {n} identical {esc(R('epic'))} piece{'s' if n > 1 else ''} (same slot and look)"])
    epics_per_legendary = 1 + sum(steps)
    al = [esc(T('menu.gear.look_' + sp['_look'])) for sp in specials if sp['_slot'] == 4]
    armor_looks = ", ".join(al[:-1]) + " and " + al[-1]
    new_box = f"""<section class="wiki-card" id="new-in-{VERSION_NEW_GEAR.replace('.', '-')}">
<p><strong>New in version {VERSION_NEW_GEAR}</strong> (rolling out to the App Store and Google Play now):</p>
<ul>
<li>A fourth gear slot: <a href="#armor">{esc(T('menu.gear.slot_armor'))}</a>, which gives you shields at the start of a level.</li>
<li>Epic gear now grows through {esc(R('epic_2'))} and {esc(R('epic_3'))} to {esc(R('legendary'))}, and each step raises the level cap.</li>
<li>Merging {esc(R('common'))}, {esc(R('uncommon'))} and {esc(R('rare'))} pieces takes {merge} pieces instead of 3.</li>
<li>Boss levels, crates and keys hand out rarer gear less often. See <a href="#where-from">Where gear comes from</a>.</li>
</ul>
<p>Nobody loses gear or keys. If your gear held identical {esc(R('rare'))} pieces that made a merge at 3 pieces but not at
{merge}, the game sends you one {esc(R('rare'))} key by mail, once.</p>
</section>"""
    body = f"""{new_box}
<p>Wear gear on your hero to run faster, blast harder and stay safe. There are four slots:
{esc(T('menu.gear.slot_helmet'))}, {esc(T('menu.gear.slot_armor'))}, {esc(T('menu.gear.slot_gloves'))} and
{esc(T('menu.gear.slot_boots'))}. Each slot has three looks, and each look has its own special. A card's colour is its
rarity.</p>
<h2 id="slots">The four slots and what levels give</h2>
<p>Gear levels belong to the slot, not to the piece: level up your Boots once and every pair you wear counts at that
level, up to the cap of the piece's rarity.</p>
{table(['Slot', 'What it does', 'What levelling up adds'], slot_rows, 'stack')}
<section id="armor">
<h3>{esc(T('menu.gear.slot_armor'))}</h3>
<p>{esc(T('menu.gear.slot_armor'))} is worn on the chest. Its looks are {armor_looks}.
Its level gives you shields at the start of a level ({' and '.join(f'one at Lv {x}' for x in armor)}). Lv {armor[-1]} is above the
plain {esc(R('epic'))} cap of Lv {caps[3]}, so the second shield takes an {esc(R('epic_3'))} or {esc(R('legendary'))} piece.
Its specials are in the <a href="#specials">table below</a>: each one is a chance to start each round with something extra.
{esc(T('menu.gear.slot_armor'))} gets its own Leaflets, like the other slots.</p>
</section>
<h2 id="level-up">Levelling up</h2>
<p>Tap LEVEL UP on the Gear screen. Every level costs coins plus Leaflets of that slot (Helmet Leaflets for the Helmet,
Armor Leaflets for Armor, and so on). A piece starts at Lv 1 and levels up to its rarity's cap.</p>
<h3 id="caps">Level caps, and the total cost to reach them</h3>
{table(['Rarity', 'Level cap', 'Coins from Lv 1', 'Leaflets from Lv 1'], cap_rows)}
<h3 id="level-costs">The cost of each level</h3>
{table(['Level', 'Coins', 'Leaflets of the slot'], cost_rows)}
<h2 id="blacksmith">The Blacksmith: merging</h2>
<p>Merge pieces of one slot into one piece of the next rarity. The first piece you pick is the one you get.
{esc(R('legendary'))} is the top rarity and does not merge.</p>
{table(['Merge', 'Pieces', 'Which pieces'], merge_rows)}
<p>So one {esc(R('legendary'))} takes {epics_per_legendary} identical {esc(R('epic'))} pieces. {esc(R('epic_2'))} and {esc(R('epic_3'))}
keep the {esc(R('epic'))} special; what they add is a higher level cap ({epic_caps[0]} and {epic_caps[1]}). The gear card shows
I, II or III on an {esc(R('epic'))} piece. QUICK MERGE merges all the {esc(R("common"))} and {esc(R("uncommon"))} pieces you are not wearing at once.</p>
<h2 id="specials">Specials</h2>
<p>Every look has one special. A rarer piece has a stronger special.</p>
{table(['', 'Piece', 'Special'] + rar, rows, 'icons stack')}
{gear_sources()}"""
    return wiki_page("gear", "Gear", "Helmet, Armor, Gloves and Boots: four slots, twelve looks, five rarities.", body,
                     "Boombaland gear: the Armor slot, levels and costs, Epic II and III, merging, specials, and where gear comes from.")


def gear_sources():
    """Where gear comes from, and how to get Epic and Legendary (from the catalog; no number typed by hand)."""
    R = lambda r: T("menu.gear.rarity_" + r)  # noqa: E731
    bosses = blocks(PROG, "_bosses", "_hero")
    slot_name = {0: "a piece of a random slot", 1: T("menu.gear.slot_boots"), 2: T("menu.gear.slot_gloves"),
                 3: T("menu.gear.slot_helmet"), 4: T("menu.gear.slot_armor")}
    boss_rows = []
    for b in bosses:
        piece = slot_name[b["_firstGearSlot"]]
        if b["_firstGearSlot"]:
            piece = f"{R(RARITIES[b['_firstGearRarity'] - 1])} {piece}"
        else:
            piece = f"{an(R(RARITIES[b['_firstGearRarity'] - 1]))} {piece[2:]}"
        boss_rows.append([f"Level {b['_levelIndex'] + 1}", esc(piece), f"{esc(an(R(RARITIES[b['_firstKey'] - 1])))} key"])
    hard, imp = field(PROG, "_hardFirstWinKey"), field(PROG, "_impossibleFirstWinKey")
    crate = field(PROG, "_gearCratePercent")
    cr = [(R(r), field(PROG, f"_crate{r.capitalize()}Percent")) for r in RARITIES[:3]]
    shop = blocks(PROG, "_shopGear", "_rarity")
    shop_txt = ", ".join(f"{R(RARITIES[g['_rarity'] - 1])} {g['_coins']} coins" if g["_coins"] else
                         f"{R(RARITIES[g['_rarity'] - 1])} {g['_gems']} gems" for g in shop)
    chests = {RARITIES[c["_kind"] - 1]: c for c in blocks(PROG, "_chests", "_kind")}
    ep, lg = chests["epic"], chests["legendary"]
    lucky_pct, lucky_pity = field(PROG, "_bonusPercent"), field(PROG, "_bonusPity")
    steps = packed(raw(PROG, "_epicStepInputs"))
    merge = field(PROG, "_mergeInputs")
    return f"""<h2 id="where-from">Where gear comes from</h2>
<ul>
<li><strong>Crates in levels:</strong> from Level {field(PROG, '_gearCrateFromLevelIndex') + 1}, every win has a {crate}% chance of a gear crate
(always on your first win of Level {field(PROG, '_gearCrateFirstClearLevelIndex') + 1}). A crate holds one piece:
{', '.join(f'{esc(n)} {p}%' for n, p in cr if p)}.</li>
<li><strong>Boss levels:</strong> your first Normal win of a boss level gives a gear piece and a key. Your first Hard win of
each boss level gives {esc(an(R(RARITIES[hard - 1])))} key, and your first Impossible win {esc(an(R(RARITIES[imp - 1])))} key.</li>
<li><strong>Chests:</strong> every chest holds a guaranteed piece of its own rarity, plus pieces with the odds it shows.
See <a href="/wiki/chests/">Chests and keys</a>.</li>
<li><strong>The Shop:</strong> pick the piece you want: {esc(shop_txt)}. The Daily Shop sometimes sells them for less.</li>
<li><strong>The Lucky Chest:</strong> every draw gives a guaranteed {esc(R(RARITIES[field(PROG, '_guaranteedRarity') - 1]))} piece, with a
{lucky_pct}% chance of a bonus {esc(R(RARITIES[field(PROG, '_bonusRarity') - 1]))} piece (at least one within {lucky_pity} draws).</li>
</ul>
{table(['Boss level', 'First Normal win: gear', 'First Normal win: key'], boss_rows)}
<h3 id="get-epic">How to get {esc(R('epic'))} gear</h3>
<ul>
<li>Merge {merge} identical {esc(R('rare'))} pieces at the Blacksmith.</li>
<li>Buy the {esc(R('epic'))} piece you want in the Shop.</li>
<li>Open an {esc(R('epic'))} Chest ({ep['_gemPrice']} gems in the Shop): 1 {esc(R('epic'))} piece is guaranteed, and each of its
{ep['_gearPieces'] - 1} other pieces is {esc(R('rare'))} {ep['_rarePercent']}% or {esc(R('epic'))} {ep['_epicPercent']}%.</li>
<li>A {esc(R('legendary'))} Chest's other pieces are {esc(R('epic'))} {lg['_epicPercent']}% of the time.</li>
<li>The Lucky Chest's {lucky_pct}% bonus piece.</li>
</ul>
<h3 id="get-legendary">How to get {esc(R('legendary'))} gear</h3>
<ul>
<li>Merge at the Blacksmith: {esc(R('epic'))} → {esc(R('epic_2'))} → {esc(R('epic_3'))} → {esc(R('legendary'))}, which takes
{1 + sum(steps)} identical {esc(R('epic'))} pieces in all.</li>
<li>Open a {esc(R('legendary'))} Chest ({lg['_gemPrice']} gems in the Shop): 1 {esc(R('legendary'))} piece is guaranteed, and each of
its {lg['_gearPieces'] - 1} other pieces is {esc(R('rare'))} {lg['_rarePercent']}%, {esc(R('epic'))} {lg['_epicPercent']}% or
{esc(R('legendary'))} {lg['_legendaryPercent']}%.</li>
</ul>
<p class="muted">Chests are not sold in Belgium.</p>"""


MECH = [  # (level asset test, codex tile key) ; the lesson system's MechanicsOn (LessonPanel.cs)
    (lambda a: re.search(r"\n    scroll:\n      enabled: 1", a), "scrolling_ground"),
    (lambda a: re.search(r"\n    ring:\n      enabled: 1", a), "shrinking_ring"),
    (lambda a: re.search(r"\n    conveyor:\n      enabled: 1", a), "conveyor_rows"),
]
SWITCH_TILE = {0: "caged_enemies", 1: "bridge_switch", 2: "timed_gates", 3: "switch_order", 4: "reverse_switch"}


def level_facts(n, a):
    facts = []
    for test, key in MECH:
        if test(a):
            facts.append(key)
    m = re.search(r"\n    levelSwitches:\n((?:\s{4}- tileX.*\n(?:\s{6}\w+: .*\n)*)*)", a)
    if m:
        for k in re.findall(r"\n\s{6}kind: (\d+)", "\n" + m.group(1)):
            key = SWITCH_TILE.get(int(k))
            if key and key not in facts:
                facts.append(key)
    return facts


LEVEL_MAP_DIR = os.path.join(ROOT, "assets", "wiki", "levels")


def level_map_html(n, name, asset_text):
    """Level n's map(s) as SVG files in assets/wiki/levels/, with a legend of the keys each one uses."""
    os.makedirs(LEVEL_MAP_DIR, exist_ok=True)
    figs = []
    for caption, board, notes in level_maps.maps_for(asset_text):
        slug = f"level-{n}" + (f"-{caption.lower().replace(' ', '-')}" if caption else "")
        title = f"Level {n}: {name}" + (f", {caption.lower()}" if caption else "") + ", map"
        doc, used = level_maps.svg(board, title)
        with open(os.path.join(LEVEL_MAP_DIR, slug + ".svg"), "w", encoding="utf-8") as f:
            f.write(doc)
        w, h = re.search(r'width="([\d.]+)" height="([\d.]+)"', doc).groups()
        keys = "".join(f"<li>{level_maps.legend_swatch(k)}<span>{esc(label)}</span></li>"
                       for k, label in level_maps.legend_items(used, board["density"]))
        note = (f'<p class="level-map-note">Not on the map: {esc("; ".join(dict.fromkeys(notes)))}.</p>' if notes else "")
        alt = f"Map of level {n}" + (f", {caption.lower()}" if caption else "") + f": {board['W']} by {board['H']} tiles"
        figs.append(f"""<figure class="level-map">
{f'<figcaption>{esc(caption)}</figcaption>' if caption else ''}<img src="/assets/wiki/levels/{slug}.svg" width="{w}" height="{h}" alt="{esc(alt)}" loading="lazy" decoding="async">
<ul class="level-map-key">{keys}</ul>{note}</figure>""")
    return f'<div class="level-maps">{"".join(figs)}</div>'


def levels_section():
    inv = {v: k for k, v in POWER.items()}
    seen_tiles, seen_pu, seen_tier = set(), set(), set()
    tier_name = {1: T("menu.codex.twig_scout"), 2: T("menu.codex.burr_bomber"), 3: T("menu.codex.tier_3")}
    rows, cards = [], []
    for n, path, a in LEVELS:
        name = T(f"menu.worlds.level_1_{n}")
        stars = star_goals(a)
        star3 = " · ".join(stars)
        new = []
        for key in level_facts(n, a):
            if key not in seen_tiles:
                seen_tiles.add(key)
                new.append(f"<a href=\"/wiki/board/#{key}\">{esc(T('menu.codex.tile_' + key))}</a>")
        pool = raw(a, "pickupPool")
        if pool and pool != "[]":
            for code in bytes.fromhex(pool):
                p = inv.get(code)
                if p in POWER_KEYS and p not in seen_pu:
                    seen_pu.add(p)
                    new.append(esc(power_name(p)))
        m = re.search(r"cpuRoster:\n((?:\s+- tier: \d+\n(?:\s{4}\w+: .*\n)*)*)", a)
        foes = []
        if m:
            for t, c in re.findall(r"tier: (\d+)\n\s+count: (\d+)", m.group(1)):
                t = int(t)
                foes.append(f"{c}× {tier_name.get(t, t)}")
                if t not in seen_tier:
                    seen_tier.add(t)
                    new.append(esc(tier_name.get(t, t)))
        special = []
        if re.search(r"bossEntrance:\n\s+- ", a):
            special.append(T("menu.codex.thorn_guard"))
        if re.search(r"\n  towers:\n\s+- ", a):
            special.append(T("menu.codex.archer"))
        if re.search(r"\n  airship:\n    enabled: 1", a):
            special.append(T("menu.codex.airship"))
        stages = len(re.findall(r"\n    - width: ", a)) if re.search(r"castlePuzzle:\n    enabled: 1", a) else 0
        castle = stages > 0
        world = "Castle Road" if "CastleRoad" in path else T("menu.worlds.green_lands")
        goals = []
        for k in range(1, 4):
            key = f"menu.common.castle_l{n}_s{k}_goal"
            if key in S:
                goals.append(f"Stage {k}: {esc(S[key])}")
        maps_html = level_map_html(n, name, a)
        rows.append([str(n), f"<a href=\"#level-{n}\">{esc(name)}</a>", esc(world), esc(star3),
                     ", ".join(esc(s) for s in special) or "–"])
        cards.append(f"""<section class="wiki-level" id="level-{n}"><h3>Level {n}: {esc(name)}</h3>
<ul>
<li><strong>Stars:</strong> {" · ".join("★ " + esc(x) for x in stars)}</li>
{f'<li><strong>Enemies:</strong> {esc(", ".join(foes))}</li>' if foes else ''}
{f'<li><strong>Also here:</strong> {esc(", ".join(special))}</li>' if special else ''}
{f'<li><strong>New here:</strong> {", ".join(new)}</li>' if new else ''}
{f'<li><strong>Castle puzzle:</strong> {stages} stages. ' + ' · '.join(goals) + '</li>' if castle else ''}
</ul>
{maps_html}</section>""")
    tiers = f"""<p>Every level has four difficulties: Easy, Normal, Hard and Impossible. {esc(T('menu.main.tour_tier'))}
{esc(T('menu.main.tour_stars'))}</p>"""
    body = f"""{tiers}
{table(['#', 'Level', 'Where', 'Star goals', 'Boss and specials'], rows)}
<h2 id="every-level">Level by level</h2>
<p>"New here" lists what a level shows you for the first time: board tiles, power-ups and enemies.</p>
<p>Each level has its map, seen from above with north at the top, drawn straight from the game's level data. Walls, gaps,
start points, switches and other special tiles are where the game puts them. On levels 1 to 20 the crates are different
every round: the game scatters them at random, so the map shows the spots where a crate can appear. Castle Road levels
(21 to 25) are built by hand, crates included, so their maps show every stage exactly.</p>
{''.join(cards)}"""
    return wiki_page("levels", "Worlds and levels", f"Boombaland has 50 levels, in {T('menu.worlds.green_lands')}, on Castle Road and on the Frostwake Isles. This page shows levels 1 to {len(LEVELS)} in {T('menu.worlds.green_lands')} and on Castle Road. {GOAL}",
                     body, "Boombaland levels 1 to 25 with their star goals, enemies, bosses and what is new on each.", clip="levels")


def board_section():
    keys = ["holes", "tiles_fall", "ground_joins", "rows_shift", "random_collapse", "switches", "bridge_switch", "conveyor_rows",
            "reverse_switch", "shrinking_ring", "caged_enemies", "timed_gates", "switch_order", "scrolling_ground"]
    out = []
    for k in keys:
        if f"menu.codex.tile_{k}" in S:
            out.append(f'<section class="wiki-level" id="{k}"><h3>{esc(T("menu.codex.tile_" + k))}</h3><p>{esc(T("menu.codex.tile_" + k + "_body"))}</p></section>')
    castle_keys = [k for k in S if re.fullmatch(r"menu\.common\.lesson_castle_l21_s1_\d", k)]
    castle = "".join(f"<li>{esc(S[k])}</li>" for k in sorted(castle_keys))
    clock = "".join(f"<li>{esc(S[k])}</li>" for k in sorted(k for k in S if re.fullmatch(r"menu\.common\.lesson_castle_clock_\d", k)))
    runes = "".join(f"<li>{esc(S[k])}</li>" for k in sorted(k for k in S if re.fullmatch(r"menu\.common\.lesson_bell_runes_\d", k)))
    body = f"""<h2 id="tiles">Board tiles</h2>
{''.join(out)}
<h2 id="castle">Castle puzzles</h2>
<p>Levels 21 to 25 on Castle Road are puzzle levels in stages. The game explains them like this:</p>
<ul>{castle}</ul>
<h3 id="castle-clock">The stage clock</h3><ul>{clock}</ul>
<h3 id="bell-runes">The bell and the runes</h3><ul>{runes}</ul>
<p>A castle level gives you {field(PROG, '_castleAttemptRetries', 5) if '_castleAttemptRetries' in PROG else 'some'} retries.</p>"""
    return wiki_page("board", "Board tiles and castle puzzles", "Bridges, belts, cages, gates and push blocks: what the tiles on the board do.",
                     body, "Boombaland board tiles and castle puzzle rules: switches, bridges, belts, gates, push blocks and the stage clock.",
                     clip="castle")


COSM = show("Assets/_Project/Resources/SO_CosmeticCatalog.asset")


def cosmetic_pool(kind):
    """CosmeticCatalog.ChestPool: the chest-source (5) cosmetics whose _minChest is set and at most this chest's tier."""
    pool = []
    for m in re.finditer(r"- _id: (\w+)\n((?:\s{4}\w+: .*\n)*)", COSM):
        src = re.search(r"_source: (\d+)", m.group(2))
        mc = re.search(r"_minChest: (\d+)", m.group(2))
        kd = re.search(r"_kind: (\d+)", m.group(2))
        if src and mc and int(src.group(1)) == 5 and 0 < int(mc.group(1)) <= kind:
            pool.append((m.group(1), int(kd.group(1)) if kd else 0))
    if any(k != 2 for _, k in pool):  # ChestOdds.CosmeticKey: frames only, else "1 avatar item"
        UNSOURCED.append(f"chest {kind}: cosmetic pool holds more than frames; the wiki says frame")
    return pool


def key_sources(kind):
    """Where a key of this tier comes from, from the catalogs (the Shop's (i) text is not used: it predates 1.0.11)."""
    r = RARITIES[kind - 1]
    e = lambda n: field(ECO, n)  # noqa: E731
    out = []
    pick = field(PROG, f"_keyPickup{r.capitalize()}Percent", 0) if kind <= 3 else 0
    if pick:
        out.append(f"found in {pick}% of level wins")
    bosses = blocks(PROG, "_bosses", "_hero")
    lv = [str(b["_levelIndex"] + 1) for b in bosses if b["_firstKey"] == kind]
    if lv:
        out.append(f"the first Normal win of Level {lv[0]}" if len(lv) == 1 else f"the first Normal win of Levels {', '.join(lv[:-1])} and {lv[-1]}")
    if field(PROG, "_hardFirstWinKey") == kind:
        out.append("the first Hard win of each boss level")
    if field(PROG, "_impossibleFirstWinKey") == kind:
        out.append("the first Impossible win of each boss level")
    if kind == 1 and bosses and bosses[0].get("_replayCommonKeyPercent"):
        out.append(f"a {bosses[0]['_replayCommonKeyPercent']}% chance each time you win a boss level again")
    if any(kind in (d.get("_key"), d.get("_bonusKey")) for d in blocks(ECO, "_dailyLadder", "_coins")):
        out.append("the daily reward")
    if any(w.get("_key") == kind for w in blocks(ECO, "_weeklyChests", "_points")):
        out.append("the weekly Task Center chest")
    if kind == 1:
        out.append(f"the Shop: {e('_commonKeyCoins')} coins, {e('_commonKeysPerDay')} a day")
    elif kind == 2:
        out.append(f"the Shop: {e('_uncommonKeyCoins')} coins, {e('_uncommonKeysPerDay')} a day")
    elif kind == 3:
        out.append(f"the Shop: {e('_rareKeyGems')} gems")
    if not out:
        return "Not found in levels or won from bosses: buy the chest in the Shop."
    text = "; ".join(out) + "."
    return text[0].upper() + text[1:]


def chests_section():
    chests = blocks(PROG, "_chests", "_kind")
    mats = [field(PROG, f"_{r}ChestMaterials") for r in RARITIES]
    univ = [0, 0] + [field(PROG, f"_{r}ChestUniversalPortraits") for r in RARITIES[2:]]
    keyp = {"common": field(PROG, "_keyPickupCommonPercent"), "uncommon": field(PROG, "_keyPickupUncommonPercent"),
            "rare": field(PROG, "_keyPickupRarePercent")}
    cards = []
    for c in chests:
        r = RARITIES[c["_kind"] - 1]
        rname = T("menu.gear.rarity_" + r)
        others = c["_gearPieces"] - 1
        odds = [f"{T('menu.gear.rarity_' + rr)}: {c['_' + rr + 'Percent']}%" for rr in RARITIES if c["_" + rr + "Percent"]]
        lines = [f"<li><strong>{esc(T('menu.shop.chest_odds_guaranteed', rname))}</strong> gear piece</li>"]
        if others:
            lead = T("menu.shop.chest_odds_more", others) if others > 1 else T("menu.shop.chest_odds_more_one")
            lines.append(f"<li>{esc(lead)} {esc(', '.join(odds))}</li>")
        if c.get("_cosmeticPercent", 0) > 0 and cosmetic_pool(c["_kind"]):
            lines.append(f"<li>{esc(T('menu.shop.chest_odds_cosmetic_frame', c['_cosmeticPercent']))}. "
                         f"{esc(T('menu.shop.chest_odds_cosmetic_rule', field(COSM, '_duplicateCoins')))}</li>")
        lines.append(f"<li>{esc(T('menu.shop.chest_odds_coins', c['_coins']))}</li>")
        lines.append(f"<li>{esc(T('menu.shop.chest_odds_materials', mats[c['_kind'] - 1]))}</li>")
        port = (T("menu.shop.chest_odds_shards_chance", c["_shards"], c["_shardsPercent"]) if c.get("_shardsPercent", 100) < 100
                else T("menu.shop.chest_odds_shards", c["_shards"]))
        lines.append(f"<li>{esc(port)}</li>")
        if univ[c["_kind"] - 1]:
            lines.append(f"<li>{esc(T('menu.shop.chest_odds_universal', univ[c['_kind'] - 1]))}</li>")
        if c["_gems"]:
            lines.append(f"<li>{esc(T('menu.shop.chest_odds_gems', c['_gems']))}</li>")
        price = f"or {c['_gemPrice']} gems in the Shop" if c["_gemPrice"] else "keys only"
        opens = (f"Opens with {an(rname)} key, or buy it for {c['_gemPrice']} gems in the Shop." if c["_gemPrice"]
                 else f"Opens with {an(rname)} key.")
        # The Shop's whole closed-chest icon (the game's Shop shows these). Not Chests/chest_0N_*_open_01.png: those are
        # frames of the opening animation, drawn as a narrow front slice, so on a page they read as half a chest.
        img = icon(f"Assets/_Project/Art/UI/Shop/shop_{c['_kind'] + 9}_chest_{r}_icon_01.png", f"chest-{r}", 128, "")
        cards.append(f"""<section class="wiki-card" id="{r}-chest"><div class="wiki-card-head">{img}<div>
<h3>{esc(T('menu.shop.chest_name', rname) if 'menu.shop.chest_name' in S else rname + ' Chest')}</h3>
<p>{opens}</p><p><strong>{esc(rname)} keys:</strong> {esc(key_sources(c['_kind']))}</p></div></div>
<ul>{''.join(lines)}</ul></section>""")
    lucky = {k: field(PROG, k) for k in ("_guaranteedRarity", "_bonusRarity", "_bonusPercent", "_bonusPity", "_freePerWeek", "_drawGems", "_tenDrawGems")}
    gr = T("menu.gear.rarity_" + RARITIES[lucky["_guaranteedRarity"] - 1])
    br = T("menu.gear.rarity_" + RARITIES[lucky["_bonusRarity"] - 1])
    body = f"""<p><strong>Every chest shows what it guarantees before you open it.</strong> Each chest always holds one gear
piece of its own rarity; only the extra pieces are rolled, and the game shows their odds on the chest. A
{T('menu.gear.rarity_common')} key turns up in {keyp['common']}% of games, an {T('menu.gear.rarity_uncommon')} key in
{keyp['uncommon']}% and a {T('menu.gear.rarity_rare')} key in {keyp['rare']}%.</p>
<p>Since version {VERSION_NEW_GEAR} (rolling out to the stores now), boss levels and wins give lower keys than before, and
{T('menu.gear.rarity_epic')} and {T('menu.gear.rarity_legendary')} Chests come from the Shop. The chests themselves, what they
hold and their prices did not change. How a chest's pieces become better gear: <a href="/wiki/gear/">Gear</a>.</p>
{''.join(cards)}
<h2 id="lucky-chest">{esc(T('menu.shop.lucky_title'))}</h2>
<ul>
<li><strong>{esc(T('menu.shop.lucky_guaranteed', 1, gr))}</strong> gear piece, every draw, shown before you draw.</li>
<li>{esc(T('menu.shop.lucky_bonus', lucky['_bonusPercent'], br))}. {esc(T('menu.shop.lucky_bonus_random'))}</li>
<li>{esc(re.sub(r"</?b>", "", T('menu.shop.lucky_pity', br, lucky['_bonusPity'])))}.</li>
<li>{lucky['_freePerWeek']} free draw a week; then {lucky['_drawGems']} gems a draw, or {lucky['_tenDrawGems']} gems for 10.</li>
</ul>
<p>{esc(T('menu.shop.chests_not_sold'))}</p>"""
    return wiki_page("chests", "Chests and keys", "What is in every chest, with the guaranteed item and the odds the game shows.",
                     body, "Boombaland chests and the Lucky Chest: guaranteed item, odds, coins and portraits, and where keys come from.")


def currencies_section():
    e = lambda n: field(ECO, n)  # noqa: E731
    ladder = blocks(ECO, "_dailyLadder", "_coins")
    rows = []
    for i, d in enumerate(ladder, 1):
        parts = []
        for k, label in [("_coins", "coins"), ("_gems", "gems"), ("_energy", "energy"), ("_leaves", "Leaflets"),
                         ("_portraits", "portraits"), ("_universalPortraits", "universal portraits")]:
            if d.get(k):
                lab = label[:-1] if d[k] == 1 and label.endswith("s") else label
                parts.append(f"{d[k]} {lab}")
        if d.get("_key"):
            parts.append(f"{an(T('menu.gear.rarity_' + RARITIES[d['_key'] - 1]))} key")
        rows.append([f"Day {i}", ", ".join(parts) or "–"])
    ic = lambda f, n: icon(f"Assets/_Project/Art/UI/Menu/{f}.png", n, 64, "", "wiki-icon wiki-icon--sm")  # noqa: E731
    body = f"""<section class="wiki-card" id="energy"><h2>{ic('ui_top_icon_energy_full', 'energy')} Energy</h2>
<p>{esc(T('menu.main.tour_energy', e('_energyPerGame'), 'minute' if e('_secondsPerEnergyPoint') == 60 else str(e('_secondsPerEnergyPoint')) + ' s', e('_energyCap')))}
You start with {e('_startingEnergy')}. Watching an ad gives {e('_adEnergyReward')} energy (up to {e('_adEnergyRewardsPerDay')} times a day).</p></section>
<section class="wiki-card" id="coins"><h2>{ic('ui_top_icon_coin', 'coin')} Coins</h2>
<p>{esc(T('menu.main.tour_coins'))} A first win of a level gives {e('_campaignFirstClearCoins')} coins, a replay {e('_campaignReplayCoins')},
plus {e('_coinsPerStar')} for every star. Coins also pay for gear levels and hero stars.</p></section>
<section class="wiki-card" id="gems"><h2>{ic('ui_top_icon_gem', 'gem')} Gems</h2>
<p>{esc(T('menu.main.tour_gems'))} Achievements pay gems, and so does the daily reward on some days.</p></section>
<h2 id="daily">{esc(T('menu.daily.login_title'))}</h2>
<p>{esc(T('menu.main.tour_daily'))}</p>
{table(['Day', 'Reward'], rows)}"""
    return wiki_page("currencies", "Energy, coins and gems", "The three things you collect and spend, and the daily reward.",
                     body, "Boombaland energy, coins and gems: how you earn them, what they cost, and the daily rewards.")


def achievements_section():
    entries = blocks(ACH, "entries", "id")
    cats = {}
    for en in entries:
        cats.setdefault(en.get("category", "other"), []).append(en)
    out = []
    for cat, items in cats.items():
        rows = []
        for en in items:
            aid = en["id"]
            stem = aid.replace("boomworld.", "").replace(".", "_")
            ipath = f"Assets/_Project/Art/UI/Achievements/ui_achievement_{stem}.png"
            try:
                im = icon(ipath, "ach-" + stem, 64, "")
            except subprocess.CalledProcessError:
                im = ""
                UNSOURCED.append(f"achievement icon {ipath}")
            rows.append([im, f"<strong>{esc(T('achievement.' + aid + '.title'))}</strong>", esc(T("achievement." + aid + ".before")),
                         f"{en.get('gems', 0)} gem{'s' if en.get('gems', 0) != 1 else ''}"])
        out.append(f"<h2 id=\"{esc(cat)}\">{esc(cat.capitalize())}</h2>" + table(["", "Achievement", "How", "Reward"], rows, "icons"))
    return wiki_page("achievements", "Achievements", f"All {len(entries)} achievements, also in Game Center and Google Play Games.",
                     "".join(out), "Every Boombaland achievement, how to earn it, and where it shows up: Game Center and Google Play Games.")


def start_section():
    training = [k for k in S if k.startswith("menu.codex.training_")]
    tour = ["menu.main.tour_levels", "menu.main.tour_stars", "menu.main.tour_tier", "menu.main.tour_energy", "menu.main.tour_shop_back"]
    e = lambda n: field(ECO, n)  # noqa: E731
    body = f"""<h2 id="goal">The story</h2>
<p>{esc(S['menu.settings.mail_welcome_body'].split(chr(10))[0])} {esc(GOAL)}</p>
<h2 id="controls">Controls</h2>
<p>Move with the joystick, tap the bomb button to drop a bomb, and tap the skill button to use your hero's skill.
Joystick and button settings are under Settings › Controls.</p>
<h2 id="first-steps">Your first steps</h2>
<ul>{''.join(f'<li>{esc(T(k, e("_energyPerGame"), "minute", e("_energyCap")))}</li>' for k in tour)}</ul>
<h2 id="tips">Tips from the game</h2>
<ul>
<li>{esc(T('menu.codex.kick_effect'))}</li>
<li>{esc(T('menu.codex.training_harmless')) if 'menu.codex.training_harmless' in S else ''}</li>
<li>{esc(T('menu.codex.open_edge_hint'))}</li>
<li>{esc(T('menu.codex.random_collapse_hint'))}</li>
<li>{esc(T('menu.main.hint_chests'))}</li>
<li>{esc(T('menu.main.hint_tasks'))}</li>
</ul>"""
    return wiki_page("getting-started", "Getting started", "Controls, your first levels, and tips straight from the game.", body,
                     "How to play Boombaland: touch controls, first steps and beginner tips.", clip="basics")


def faq_section():
    body = f"""<h2 id="save">Is my progress saved?</h2>
<p>Yes. Your progress is saved on your device, and a copy is kept in your iCloud (iPhone and iPad) or Google Play Games
account (Android) when you are signed in. Settings › Account › Cloud save across devices keeps the same save on your other
devices of the same kind. The <a href="/privacy/#2-8-cloud-saves">Privacy Policy, section 2.8</a> has the details.</p>
<h2 id="restore">I bought something on a new device. How do I get it back?</h2>
<p>Sign in to the same Apple ID or Google account and tap Settings › Account › Restore Purchases. Permanent purchases such
as No Ads come back. See <a href="/support/#how-do-i-get-my-no-ads-or-unlimited-energy-back-on-a-new-device">Support</a>.</p>
<h2 id="refund">How do I get a refund?</h2>
<p>Refunds are handled by Apple or Google: see <a href="/support/#how-do-i-get-a-refund">Support</a>.</p>
<h2 id="delete">How do I delete my data?</h2>
<p>Settings › Account › Delete my data. See <a href="/support/#delete-your-account-and-data">Support</a> for what it deletes.</p>
<h2 id="chests-random">Are chests random?</h2>
<p>Every chest names its guaranteed gear piece before you open it, and shows the odds of everything else. See
<a href="/wiki/chests/">Chests and keys</a>.</p>
<h2 id="energy-out">I ran out of energy.</h2>
<p>{esc(T('menu.main.tour_energy', field(ECO, '_energyPerGame'), 'minute', field(ECO, '_energyCap')))}</p>
<h2 id="contact">Something else?</h2>
<p>Mail <a href="mailto:{build.MAIL}">{build.MAIL}</a>.</p>"""
    return wiki_page("faq", "FAQ", "Saves, purchases, refunds and your data.", body, "Boombaland FAQ: saving your progress, restoring purchases, refunds, deleting your data, chests and energy.")


def whatsnew_section():
    n = lambda k: esc(T("menu.codex." + k))  # noqa: E731
    if build.stores_live():
        status = "Boombaland is out on the App Store and Google Play."
    elif build.partial_live():
        on, soon = build.partial_live()
        status = f"Boombaland is out on {build.STORE_NAMES[on]}. Coming soon to {build.STORE_NAMES[soon]}."
    else:
        status = "Coming soon: Boombaland is not in the App Store or on Google Play yet."
    # 1.0.11's lines are the game's own patch notes (the in-game mail, menu.settings.mail_111_*), minus the World 2 lines:
    # levels 26-50 are not released, so the wiki does not mention them.
    v111 = "".join(f"<li>{esc(T('menu.settings.mail_111_' + k))}.{link}</li>" for k, link in (
        ("armor", ' See <a href="/wiki/gear/#armor">Gear</a>.'),
        ("epic", ' See <a href="/wiki/gear/#blacksmith">the Blacksmith</a>.'),
        ("banshee", "")))
    body = f"""<h2 id="v1-0-11">Version {VERSION_NEW_GEAR}</h2>
<p>Rolling out to the App Store and Google Play now.</p>
<ul>
{v111}
<li>Gear comes slower: boss levels, crates and keys give rarer gear less often, and the Shop's {esc(T('menu.gear.rarity_rare'))} and
{esc(T('menu.gear.rarity_epic'))} pieces cost more. Nobody loses gear or keys. See <a href="/wiki/gear/#where-from">Where gear comes from</a>.</li>
</ul>
<h2 id="v1-0-7">Version 1.0.7</h2>
<ul>
<li>A fresh look: bigger blasts, score popups and a new health and score bar.</li>
<li>Three star goals in every level, such as &ldquo;Win in 120 seconds&rdquo; or &ldquo;Defeat with a bomb chain&rdquo;. See <a href="/wiki/levels/">Levels</a>.</li>
<li>Living arenas: trees sway, islands float, and each round has its own time of day.</li>
<li>A new Home screen with a level carousel under a blue sky.</li>
<li>Revive with full health, once per game, and a clearer defeat screen.</li>
<li>Replays now show bosses, effects and sound.</li>
<li>Many fixes: Daily Shop, buttons, popups and sign-in.</li>
</ul>
<h2 id="v1-0">The first release</h2>
<p>{status}</p>
<ul>
<li>25 levels across Green Lands and Castle Road, each in Easy, Normal, Hard and Impossible.</li>
<li>Six heroes: Blom, Gusto, Frosta, Zappy, Ember and Banshee.</li>
<li>Bosses and special enemies: {n('thorn_guard')}, {n('archer')}, {n('airship')}, {n('shellback')} and {n('cobblewatch')}.</li>
<li>Gear, the Blacksmith, chests that show what they guarantee, and the Lucky Chest.</li>
<li>Daily rewards, daily and weekly tasks, and achievements in Game Center and Google Play Games.</li>
</ul>"""
    return wiki_page("whats-new", "What's new", "Patch notes, newest first.", body, "Boombaland patch notes and version history: what is in each release of the game, newest first.")


GOAL = build.GOAL


def index_section(pages):
    cards = "".join(f'<li><a href="/wiki/{s}/">{esc(t)}</a></li>' for s, t, *_ in pages)
    body = f"""<p>{esc(GOAL)}</p>
<ul class="wiki-index">{cards}</ul>"""
    return wiki_page("", "Boombaland Wiki", "Everything about Boombaland, straight from the game's own data.", body,
                     "The Boombaland wiki: heroes, enemies, bosses, power-ups, gear, levels, chests, achievements and tips.")


def main():
    # The level-map legend names the game's characters as the game does (never the internal asset names).
    level_maps.LEGEND.update({"shellback": T("menu.codex.shellback"), "cobble": T("menu.codex.cobblewatch") + " (on the wall)",
                              "airship": T("menu.codex.airship") + "'s side"})
    sections = [start_section(), heroes_section_wrapper(), enemies_section(), powerups_section(), levels_section(), board_section(),
                gear_section(), chests_section(), currencies_section(), achievements_section(), faq_section(), whatsnew_section()]
    index = index_section(sections)
    PAGES.insert(0, PAGES.pop())  # index first in the nav
    all_pages = [index] + sections
    render_all(all_pages)
    with open(os.path.join(ROOT, "wiki", "search.json"), "w", encoding="utf-8") as f:
        json.dump(SEARCH, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wiki: {len(all_pages)} pages, {len(os.listdir(ICON_DIR))} icons")
    if UNSOURCED:
        print("UNSOURCED / not found:")
        for u in sorted(set(UNSOURCED)):
            print("  ", u)


def heroes_section_wrapper():
    return hero_section()


if __name__ == "__main__":
    main()
