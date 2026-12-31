"""Ein Ausgabekanal für alle Räume einschließlich manueller Erinnerung."""
import asyncio
from time import monotonic

def button(name, op, room=""):
    icon, fill, ink, edge = {
        "extend": ("mdi:timer-plus-outline", "#c5e3ff", "#0b3258", "#80bfff"),
        "ack": ("mdi:check-circle-outline", "#a9efd4", "#073e32", "#63ceaa"),
        "pause": ("mdi:pause-circle-outline", "#453652", "#ffe4aa", "#edc881"),
    }[op]
    style = """
        ha-card {
          background: FILL !important;
          color: INK !important;
          --primary-text-color: INK;
          --state-icon-color: INK;
          --paper-item-icon-color: INK;
          border: 2px solid EDGE !important;
          border-radius: 16px !important;
          min-height: 84px;
          box-sizing: border-box;
          box-shadow: 0 3px 6px #0002 !important;
          padding: 12px 6px !important;
          cursor: pointer;
        }
        ha-state-icon, ha-icon, ha-state-icon::part(icon) { color: INK !important; }
        .name, #name {
          color: INK !important;
          font-size: 17px !important;
          font-weight: 700 !important;
          line-height: 1.25;
          white-space: normal !important;
          text-align: center;
        }
        ha-card:active { transform: scale(.97); filter: brightness(.9); }
        ha-card:focus-visible { outline: 3px solid white; outline-offset: 2px; }
    """.replace("FILL", fill).replace("INK", ink).replace("EDGE", edge)
    return dict(type="button", name=name, show_icon=True, icon=icon, icon_height="32px",
                card_mod={"style": style},
                tap_action={"action":"perform-action", "perform_action":"lueftungsmanager.bedienen",
                            "data":dict(op=op, id=room)})


def cards(warnings, outside, c):
    def degrees(v):
        return "nicht verfügbar" if v is None else f"{v:.1f} °C"
    result = []
    for i, r in warnings.items():
        note = "10 Minuten abgelaufen" if i == "manual" else (
            "Fenster weiterhin offen" if "on" in r["values"].values() else "Fensterzustand unklar")
        result.append(dict(type="markdown", content=f"### {r['name']} · {note}\n\n"
                           f"Innen {degrees(r.get('inside'))} · Außen {degrees(outside)}"))
        result.append(dict(type="horizontal-stack", cards=[
            button(f"+ {c['extra']} Min.", "extend", i), button("Quittieren", "ack", i)]))
    result.append(button(f"Alle Räume {c['hours']} Std. pausieren", "pause"))
    return dict(type="vertical-stack", cards=result)


class Tablet:
    def __init__(self, hass):
        self.hass = hass
        self.last = self.shown = -1e9
        self.content = self.volume = self.task = None
        self.error = ""
        self.current = None
        self.interrupt = asyncio.Event()
        self.played = False

    def busy(self):
        def state(k):
            s = self.hass.states.get(k)
            return s.state if s else None
        cfg = self.current[0]
        priority = cfg.get("priority")
        return bool(priority and state(priority) != "0") or any(
            state(k.strip()) == "on" for k in cfg.get("inhibit","").split(",") if k.strip())

    def update(self, c, warnings, outside):
        self.current = (c, warnings, outside)
        if not warnings or c["observe"] or self.busy() or not c["speech"]:
            self.interrupt.set()
        if self.task and not self.task.done():
            return
        if not warnings and self.content is None and self.volume is None and not self.played:
            return
        if c["observe"] and self.content is None and self.volume is None and not self.played:
            return
        self.task = self.hass.async_create_task(self.sync())

    async def call(self, service, **data):
        domain, name = service.split(".")
        try:
            async with asyncio.timeout(8):
                await self.hass.services.async_call(domain, name, data, blocking=True)
            return True
        except Exception as exc:
            self.error = f"{service} · {type(exc).__name__}"
            return False

    async def sync(self):
        c, warnings, outside = self.current
        now = monotonic()
        player_id = c.get("player", "")
        target = dict(browser_id=[c.get("browser","")], tag="lm-wohnung")
        active = bool(warnings) and not c["observe"] and not self.busy()
        if not active or not c["popup"]:
            if self.content is not None and await self.call("browser_mod.close_popup", **target):
                self.content = None
        if not active or not (c["sound"] or c["speech"]):
            self.last = -1e9
            if self.played and player_id and not self.busy():
                await self.call("media_player.media_stop", entity_id=player_id)
            self.played = False
            if self.volume is not None:
                if player_id and not self.busy():
                    await self.call("media_player.volume_set", entity_id=player_id, volume_level=self.volume)
                self.volume = None
        if not active:
            return
        body = cards(warnings, outside, c)
        popup = c["browser"] and c["popup"] and (body != self.content or now-self.shown >= 60)
        sound = player_id and ((c["sound"] and c["chime"]) or (c["speech"] and c["tts"])) and now-self.last >= c["repeat"]
        if not popup and not sound:
            return
        self.error = ""
        if c["screen"]:
            await self.call("switch.turn_on", entity_id=c["screen"])
        if popup and not self.content and c["foreground"]:
            await self.call("button.press", entity_id=c["foreground"])
        if popup and not self.busy() and self.current == (c, warnings, outside):
            if await self.call("browser_mod.popup", **target, title="Bitte Fenster schließen",
                               dismissable=False, content=body):
                self.content, self.shown = body, now
        if sound and not self.busy() and self.current == (c, warnings, outside):
            self.interrupt.clear()
            self.last = now
            player = self.hass.states.get(player_id)
            if c["volume_helper"] and self.volume is None and player:
                self.volume = player.attributes.get("volume_level", 0.5)
            level = self.hass.states.get(c["volume_helper"]) if c["volume_helper"] else None
            try:
                volume = float(level.state) / 100 if level else .75
            except ValueError:
                volume = .75
            if level:
                await self.call("media_player.volume_set", entity_id=player_id, volume_level=max(0,min(1,volume)))
            if c["sound"] and c["chime"] and not self.busy() and self.current == (c, warnings, outside):
                self.played = True
                await self.call("media_player.play_media", entity_id=player_id,
                                media_content_id=c["chime"], media_content_type="music")
                if c["speech"] and c["tts"]:
                    try:
                        await asyncio.wait_for(self.interrupt.wait(), 2)
                    except TimeoutError:
                        pass
            latest, remaining, _ = self.current
            if (remaining and latest.get("tts") and latest["speech"] and not latest["observe"]
                    and not self.interrupt.is_set() and not self.busy()):
                self.played = True
                await self.call("tts.speak", entity_id=latest["tts"],
                                media_player_entity_id=player_id, message=latest["message"],
                                cache=True, language="de")
            self.last = monotonic()
            if not self.current[1] or self.current[0]["observe"] or self.busy():
                await self.sync()

    async def close(self):
        self.interrupt.set()
        if self.task:
            await self.task
        self.current = (dict(self.current[0] if self.current else {}, observe=True), {}, None)
        await self.sync()
