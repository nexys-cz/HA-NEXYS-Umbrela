"""Sezení a názvy zón z výkresu radaru.

Dotýkající se kusy se stejným popiskem jsou jeden celek, stejně to počítá
program radaru (umbrela_room.h, group_items) i jeho stránka.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re

SEAT_WORDS = ("auč", "auc", "řesl", "resl", "ostel", "ohovk", "idle", "edačk", "edack", "ůžko", "uzko", "tolič", "tolic")
CHAIR = ("idle", "tolič", "tolic")
# Řádky, které popisují předchozí kus. U = druh uložený přímo (od firmwaru 0.10.0), jinak se pozná z popisku.
DETAILS = ("P", "R", "A", "L", "H", "I", "C", "X", "E", "U", "o")


@dataclass(frozen=True)
class Seat:
    """Jeden celek k sezení nebo ležení."""

    ids: frozenset[int]  # stálá čísla jeho kusů
    name: str


def revision(raw: bytes) -> int:
    """Otisk výkresu, stejně ho počítá radar (plan_rev)."""
    value = 2166136261
    for byte in raw:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value


def _has(name: str, words: tuple[str, ...]) -> bool:
    return any(w in name for w in words)


def _rows(text: str):
    for row in text.split("\n")[1:]:
        part = row.split(",", 5)
        if len(part) == 6:
            try:
                yield part[0], [int(p) for p in part[1:5]], part[5]
            except ValueError:
                continue


def complete(text: str) -> bool:
    """Přišel celý výkres?"""
    return text.startswith("v1\n") and text.endswith("\n")


def zone_names(text: str) -> dict[int, str]:
    """Vlastní názvy zón."""
    return {n[0]: label for kind, n, label in _rows(text) if kind == "Z" and label}


def views(text: str) -> int:
    """Co chtějí okna ukázat venku: 1 = denní dobu, 2 = počasí, 3 = obojí."""
    out, window = 0, False
    for kind, n, _ in _rows(text):
        if kind == "H" and window:
            out |= n[3] & 3
        if kind not in DETAILS:
            window = kind == "O"
    return out


def seats(text: str) -> list[Seat] | None:
    """Vše, na čem se dá být. None = výkres není celý nebo v něm chybí čísla kusů (firmware před 0.9.8)."""
    if not complete(text):
        return None
    items: list[dict] = []
    last: dict | None = None
    for kind, n, label in _rows(text):
        if kind in DETAILS:
            if last is not None and kind == "A":
                last["a"], last["x"], last["y"] = n[0], last["x"] + n[1] / 100, last["y"] + n[2] / 100
            if last is not None and kind == "I":
                last["id"] = n[0]
            if last is not None and kind == "U":
                last["chair"] = label in ("chair", "office", "gchair")
            continue
        last = None
        if kind.upper() == "G" or (kind.upper() == "F" and _has(label, SEAT_WORDS)):
            last = {"x": n[0], "y": n[1], "w": n[2], "h": n[3], "a": 0, "id": 0, "round": kind.islower(), "name": label, "chair": _has(label, CHAIR)}
            items.append(last)
    if any(not it["id"] for it in items):
        return None

    for i, it in enumerate(items):
        it["group"] = i
        it["single"] = it["round"] or not it["name"] or it["chair"]
        # levý horní roh v soustavě natočené stejně jako nábytek
        q = math.radians(it["a"])
        mx, my = it["x"] + it["w"] / 2, it["y"] + it["h"] / 2
        it["fx"] = mx * math.cos(q) + my * math.sin(q) - it["w"] / 2
        it["fy"] = -mx * math.sin(q) + my * math.cos(q) - it["h"] / 2
    again = True
    while again:
        again = False
        for a in items:
            for b in items:
                if a["group"] >= b["group"] or a["single"] or b["single"] or a["name"] != b["name"] or a["a"] != b["a"]:
                    continue
                if (a["fx"] > b["fx"] + b["w"] + 5 or b["fx"] > a["fx"] + a["w"] + 5
                        or a["fy"] > b["fy"] + b["h"] + 5 or b["fy"] > a["fy"] + a["h"] + 5):
                    continue
                b["group"] = a["group"]
                again = True

    groups: dict[int, list[dict]] = {}
    for it in items:
        groups.setdefault(it["group"], []).append(it)
    return [Seat(frozenset(p["id"] for p in g), g[0]["name"].strip() or "Sezení") for g in groups.values()]


# Co se nabízí, i když to ve výkresu není zaškrtnuté. Stejné pravidlo má stránka radaru.
TV = re.compile(r"telev|^tv|\stv")
HEATER = re.compile(r"radiát|topen|bojler|kotel")


WALLS = ("nahoře", "dole", "vlevo", "vpravo")
# Kusy s druhem uloženým přímo, které se k propojení nabízejí samy
DRAWN = {"tv": "tv", "radiator": "heater", "ac": "ac", "heatpump": "ac", "heatpumpin": "ac", "gasboiler": "heater", "boiler": "heater", "stoveboiler": "heater", "floorheat": "heater", "gdoor": "gate", "vacuum": "vacuum"}
SHADES = {1: "žaluzie", 2: "svislé žaluzie", 3: "roleta", 4: "závěs"}


@dataclass(frozen=True)
class Device:
    """Kus ve výkresu, ke kterému jde vybrat entitu."""

    key: str   # číslo kusu, u žaluzií s písmenem c, u LED na nábytku s písmenem l
    kind: str  # light, tv, heater, ac, gate, vacuum, window (i dveře), cover, other
    name: str  # v celém výkresu jen jednou


def devices(text: str) -> list[Device]:
    """Kusy zaškrtnuté k propojení v pořadí podle výkresu."""
    found: list[dict] = []
    last: dict | None = None
    for kind, n, label in _rows(text):
        if kind in DETAILS:
            if last is not None and kind == "L":
                last["light"] = True
            if last is not None and kind == "H":
                last["link"] = bool(n[0])
                # Samé nuly má okno z firmwaru 0.9.11 a 0.9.12: čidlo i žaluzie
                last["shade"], last["contact"] = (n[1], bool(n[2])) if n[1] or n[2] or n[3] else (1, True)
            if last is not None and kind == "E":
                last["led"] = n[0] > 0
            if last is not None and kind == "I":
                last["id"] = n[0]
            if last is not None and kind == "U":
                last["is"] = DRAWN.get(label, "other")
            # Vlastní název dveří nebo okna, od firmwaru 0.17.0
            if last is not None and kind == "o" and last["opening"] and label.strip():
                last["name"] = label.strip()
            continue
        last = None
        if kind.upper() in ("F", "G", "K", "T", "N"):
            last = {"id": 0, "light": False, "link": None, "name": label.strip(), "opening": False, "led": False, "is": None}
            found.append(last)
        elif kind in ("O", "D") and 0 <= n[0] < 4:
            last = {"id": 0, "light": False, "link": None, "name": f"{'Okno' if kind == 'O' else 'Dveře'} {WALLS[n[0]]}", "opening": True}
            found.append(last)
    out: list[Device] = []
    used: set[str] = set()
    seen: dict[str, int] = {}
    for it in found:
        # číslování stejných názvů jako v seznamu prvků na stránce radaru
        base = it["name"] or ("Světlo" if it["light"] else "Bez popisku")
        seen[base] = seen.get(base, 0) + 1
        low = it["name"].lower()
        kind = "other" if it["opening"] else "light" if it["light"] else it["is"] if it["is"] else "tv" if TV.search(low) else "heater" if HEATER.search(low) else "other"
        linked = kind != "other" if it["link"] is None else it["link"]
        led = not it["opening"] and it["led"]
        if not it["id"] or not (linked or led):
            continue
        name = next(t for t in (base if n == 1 else f"{base} {n}" for n in range(seen[base], 2000)) if t not in used)
        used.add(name)
        if it["opening"]:
            if it["contact"]:
                out.append(Device(str(it["id"]), "window", name))
            if it["shade"] in SHADES:
                out.append(Device(f"{it['id']}c", "cover", f"{name} – {SHADES[it['shade']]}"))
        else:
            if linked:
                out.append(Device(str(it["id"]), kind, name))
            if led:
                out.append(Device(f"{it['id']}l", "light", f"{name} – LED"))
    return out


def match(old: dict[str, dict], now: list[Seat], prefix: str = "") -> dict[str, dict]:
    """Přiřadí sezení z výkresu k dosavadním čidlům.

    Čidlo patří celku, dokud z něj zbývá aspoň jeden kus. Přesun ani přejmenování
    ho nezmění, číslo u stejných názvů (Gauč, Gauč 2) mu zůstává.
    """
    pairs = sorted(
        ((len(seat.ids & set(place["ids"])), seat.name == place["name"], key, i)
         for key, place in old.items() for i, seat in enumerate(now) if seat.ids & set(place["ids"])),
        key=lambda p: (-p[0], not p[1], p[2], p[3]),
    )
    owner: dict[int, str] = {}
    for _, _, key, i in pairs:
        if i not in owner and key not in owner.values():
            owner[i] = key

    out: dict[str, dict] = {}
    for i, key in owner.items():  # nejdřív ta, kterým číslo zůstává
        if old[key]["name"] == now[i].name:
            out[key] = {"ids": sorted(now[i].ids), "name": now[i].name, "number": old[key]["number"]}
    for i, seat in enumerate(now):
        key = owner.get(i)
        if key in out:
            continue
        if key is None:
            key = next((k for k in (f"{prefix}{n}" for n in sorted(seat.ids)) if k not in old and k not in out), None)
            if key is None:  # odříznutý kus, podle kterého se jmenuje čidlo zbytku
                key = next(k for k in (f"{prefix}{min(seat.ids)}_{n}" for n in range(2, 100)) if k not in old and k not in out)
        used = {p["number"] for p in out.values() if p["name"] == seat.name}
        out[key] = {"ids": sorted(seat.ids), "name": seat.name, "number": next(n for n in range(1, 100) if n not in used)}
    return out


def title(place: dict) -> str:
    """Název čidla: Gauč, Gauč 2, Gauč 3."""
    return place["name"] if place["number"] == 1 else f"{place['name']} {place['number']}"
