"""Zeitangaben intern in UTC-Epochensekunden."""
from math import isfinite

DEFAULT = dict(active=True, low=18, high=25, minutes=10, extra=10, hours=12,
               stable=120, age=180, repeat=30, sound=True, speech=True, popup=True, observe=True,
               message="Lüften beendet. Bitte Fenster schließen.",
               outside="", player="", browser="", chime="", tts="", screen="", foreground="",
               volume_helper="", priority="", inhibit="")
ROOMS = {}


def migrate(db):
    for k,v in DEFAULT.items():
        db["cfg"].setdefault(k,v)
    for room in db["rooms"].values():
        room.setdefault("humidity","")
        room.setdefault("doors", [k for k in room["contacts"]
                                  if "terrassentur" in k or "terrassentuer" in k] if "contacts" in room else [])


def humidity(raw, unit, age, limit):
    try:
        value = float(raw)
    except (ValueError, TypeError):
        return None
    if unit == "%" and 0 <= value <= 100 and 0 <= age <= limit * 60:
        return value
    return None


def temperature(raw, unit, age, limit):
    try:
        value = float(raw)
    except (ValueError, TypeError):
        return None
    if unit == "°F":
        value = (value - 32) / 1.8
    elif unit != "°C":
        return None
    if isfinite(value) and -60 <= value <= 65 and 0 <= age <= limit * 60:
        return value
    return None


def decide(c, outside, inside):
    return (outside is not None and inside is not None and outside >= c["low"]
            and (outside <= c["high"] or outside < inside))


def evaluate(state, contacts, c, outside, inside, now, blocked):
    opened = [k for k, v in contacts.items() if v == "on"]
    unknown = [k for k, v in contacts.items() if v not in ("on", "off")]
    if not opened and not unknown:
        state.clear()
        return "Geschlossen"
    if not state and not opened:
        return "Kontakt unklar"
    state.setdefault("since", now)
    state["held"] = opened + [k for k in unknown if k in state.get("held", [])]
    if blocked or state.get("ack"):
        for key in ("free", "pending", "start", "end", "extended"):
            state.pop(key, None)
        return "Quittiert" if state.get("ack") else blocked
    free = decide(c, outside, inside)
    if "free" not in state or outside is None or inside is None:
        state["free"] = free
    if free != state["free"]:
        if now - state.setdefault("pending", now) >= c["stable"]:
            state["free"] = free
    if free == state["free"]:
        state.pop("pending", None)
    if state["free"]:
        for key in ("start", "end", "extended"):
            state.pop(key, None)
        return "Dauerlüften"
    if not state.get("extended"):
        state["end"] = state.setdefault("start", now) + c["minutes"] * 60
    return "Warnung" if now >= state["end"] else "Stoßlüften"


def edit(state, old, new, values):
    if old["contacts"].keys() != new["contacts"].keys():
        if not any(k in new["contacts"] and values.get(k) != "off"
                   for k in state.get("held", [])):
            state.clear()
    if old["temp"] != new["temp"]:
        state.pop("pending", None)


def action(state, op, now, c):
    if op == "reset":
        state.clear()
    elif op == "ack" and state:
        state["ack"] = True
        state.pop("end", None)
    elif op == "extend" and state.get("end", now + 1) <= now:
        state.update(extended=True, start=now, end=now + 60 * c["extra"])


def sleep_contacts(rooms):
    return [k for r in rooms.values() for k, selected in r["contacts"].items() if selected]
