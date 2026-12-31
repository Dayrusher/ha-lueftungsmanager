import json
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from time import time
from uuid import uuid4

import voluptuous as vol
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import SupportsResponse, callback
from homeassistant.components import media_source
from homeassistant.helpers import device_registry as dr
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from .engine import DEFAULT, ROOMS, action, edit, evaluate, sleep_contacts, temperature
from .tablet import Outputs
from .engine import migrate, humidity

DOMAIN = "lueftungsmanager"
ENTITY = "sensor.lueftungsmanager"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
LIMITS = dict(low=(-40, 50), high=(-40, 50), minutes=(1, 180), extra=(1, 180),
              hours=(1, 168), stable=(0, 3600), age=(1, 1440), repeat=(5, 3600))


async def async_setup(hass, config):
    await hass.http.async_register_static_paths([StaticPathConfig(
        "/lueftung-panel.js", str(Path(__file__).with_name("panel.js")), False)])
    return True


def validate(op, data, rooms, rid):
    if op == "settings":
        if data.keys() != DEFAULT.keys():
            raise ValueError
        for key, default in DEFAULT.items():
            value = data[key]
            if key in LIMITS:
                a, b = LIMITS[key]
                if type(value) not in (int, float) or not a <= value <= b:
                    raise ValueError
            elif type(value) != type(default):
                raise ValueError
        browsers = data["browser"].split(",") if data["browser"] else []
        if len(set(browsers)) != len(browsers) or any(
                not b.strip() or b != b.strip() or b.lower() in ("all", "this", "*")
                for b in browsers):
            raise ValueError
        for key, domain in (("player","media_player"), ("screen","switch"), ("foreground","button")):
            ids = data[key].split(",") if data[key] else []
            if key != "player" and len(ids) > max(1, len(browsers)):
                raise ValueError
            if key == "player" and (len(ids) != len(set(ids)) or "" in ids):
                raise ValueError
            for item in ids:
                if item and (cv.entity_id(item) != item or not item.startswith(domain + ".")):
                    raise ValueError
        for k, domain in (("tts","tts"),("volume_helper","input_number"),("priority","todo")):
            if data[k] and cv.entity_id(data[k]).split(".")[0] != domain:
                raise ValueError
        for item in data["inhibit"].split(","):
            if item.strip():
                cv.entity_id(item.strip())
        if data["chime"] and not data["chime"].startswith(("https://","http://","media-source://")):
            raise ValueError
        if not 1 <= len(data["message"].strip()) <= 300:
            raise ValueError
        if data["low"] > data["high"] or data["outside"] == ENTITY or (data["outside"] and not cv.entity_id(data["outside"]).startswith("sensor.")):
            raise ValueError
    else:
        if not isinstance(data["name"], str) or not 1 <= len(data["name"].strip()) <= 60:
            raise ValueError
        if not isinstance(data["enabled"], bool) or not isinstance(data["contacts"], dict) or not data["contacts"]:
            raise ValueError
        if set(data) != {"name","enabled","contacts","temp","humidity","doors"} or data["temp"] == ENTITY:
            raise ValueError
        if data["humidity"] and (data["humidity"] == ENTITY or not cv.entity_id(data["humidity"]).startswith("sensor.")):
            raise ValueError
        if data["temp"] and not cv.entity_id(data["temp"]).startswith("sensor."):
            raise ValueError
        if not isinstance(data["doors"],list) or any(k not in data["contacts"] for k in data["doors"]):
            raise ValueError
        for k, v in data["contacts"].items():
            if not cv.entity_id(k).startswith("binary_sensor.") or type(v) != bool:
                raise ValueError
            if any(k in r["contacts"] for i, r in rooms.items() if i != rid):
                raise ValueError


async def async_setup_entry(hass, entry):
    store = Store(hass, 1, DOMAIN + "." + entry.entry_id)
    db = await store.async_load() or dict(cfg=DEFAULT.copy(), rooms=deepcopy(ROOMS),
                                          states={}, pause=0, manual=0)
    # Older installations may supply output targets once, before defaults are applied.
    if "player" not in db["cfg"]:
        source = Path(__file__).with_name("legacy_targets.json")
        try:
            raw = await hass.async_add_executor_job(source.read_text, "utf-8")
        except FileNotFoundError:
            db["cfg"]["observe"] = True
        else:
            targets = json.loads(raw)
            allowed = {"player", "browser", "chime", "tts", "screen", "foreground",
                       "volume_helper", "priority", "inhibit"}
            if not isinstance(targets, dict) or not targets.keys() <= allowed:
                raise HomeAssistantError("Invalid legacy output targets")
            candidate = {**DEFAULT, **targets, **db["cfg"]}
            validate("settings", candidate, {}, "")
            db["cfg"] = candidate
    migrate(db)
    rooms, states = db["rooms"], db["states"]
    tab = Outputs(hass)
    saved = None
    watched = set()

    def read(key):
        st = hass.states.get(key) if key else None
        return st.state if st else "unknown"

    @callback
    def update(_=None):
        nonlocal saved
        now = time()
        c = db["cfg"]
        watched.clear()
        watched.add(c["outside"])

        def temp(key, parse=temperature):
            st = hass.states.get(key) if key else None
            if not st or st.attributes.get("restored"):
                return None
            return parse(st.state, st.attributes.get("unit_of_measurement"),
                               now - st.last_reported.timestamp(), c["age"])

        outside = temp(c["outside"])
        if db["pause"] and now >= db["pause"]:
            db["pause"] = 0
            if db["manual"] == -1:
                db["manual"] = now + 600
                db["manual_start"] = now
        rows = {}
        for i, r in rooms.items():
            watched.update(r["contacts"])
            watched.add(r["temp"])
            watched.add(r["humidity"])
            values = {k: read(k) for k in r["contacts"]}
            inside = temp(r["temp"])
            blocked = ("Deaktiviert" if not c["active"] or not r["enabled"]
                       else "Pausiert" if db["pause"] else "")
            s = states.setdefault(i, {})
            status = evaluate(s, values, c, outside, inside, now, blocked)
            rows[i] = dict(**r, status=status, end=s.get("end"), values=values,
                           inside=inside, since=s.get("since"), pending=s.get("pending"),
                           start=s.get("start"), moisture=temp(r["humidity"], humidity))
        if db["manual"]:
            rows["manual"] = dict(name="Manuelle Erinnerung", end=db["manual"],
                start=db.get("manual_start",db["manual"]-600),
                status="Pausiert" if db["pause"] else "Warnung" if now >= db["manual"] else "Stoßlüften")
        warnings = {i:r for i,r in rows.items() if r["status"] == "Warnung"}
        order = [key for key in db.get("order", []) if key in rooms]
        order.extend(key for key in rooms if key not in order)
        db["order"] = order
        if saved != db:
            saved = deepcopy(db)
            store.async_delay_save(lambda: saved, 1)
        hass.states.async_set(ENTITY, str(len(warnings)), dict(friendly_name="Lüftungsmanager",
            cfg=c.copy(), rooms=rows, order=order, outside=outside, pause=db["pause"],
            sleep=sleep_contacts(rooms), sleep_names={k:r["name"] for r in rooms.values()
                for k,selected in r["contacts"].items() if selected}, tablet_error=tab.error))
        tab.update(c, warnings, outside)

    @callback
    def changed(event):
        if event.data["entity_id"] in watched:
            update()

    async def command(call):
        op = call.data["op"]
        i = call.data.get("id", "")
        data = dict(call.data.get("data", {}))
        if op == "room" and "doors" not in data:
            data["doors"] = [k for k in rooms.get(i, {}).get("doors", []) if k in data.get("contacts", {})]
        now = time()
        if op in ("settings", "room", "delete", "reset", "order", "test"):
            user = await hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
            if not user or not user.is_admin:
                raise HomeAssistantError("Administrator erforderlich")
        if op in ("settings", "room", "test"):
            try:
                validate("settings" if op == "test" else op, data, rooms, i)
            except (TypeError, KeyError, ValueError, vol.Invalid):
                raise HomeAssistantError("Eingaben, Grenzen und doppelte Kontakte prüfen") from None
        if op == "test":
            error = await tab.preview(data)
            if error:
                raise HomeAssistantError(error)
            return
        if op == "settings":
            if db["cfg"]["outside"] != data["outside"]:
                for s in states.values():
                    s.pop("pending", None)
            db["cfg"] = deepcopy(data)
        elif op == "order":
            order = data.get("order")
            if (not isinstance(order, list) or len(order) != len(rooms)
                    or not all(isinstance(key, str) for key in order)
                    or set(order) != set(rooms)):
                raise HomeAssistantError("Raumliste geändert. Bitte erneut sortieren.")
            db["order"] = order.copy()
        elif op == "room":
            if i and i not in rooms:
                raise HomeAssistantError("Raum wurde entfernt")
            if i:
                edit(states[i], rooms[i], data, {k:read(k) for k in data["contacts"]})
            rooms[i or uuid4().hex] = deepcopy(data)
        elif op == "delete":
            rooms.pop(i, None)
            states.pop(i, None)
        elif op == "pause":
            db["pause"] = now + 3600 * db["cfg"]["hours"]
            if db["manual"]:
                db["manual"] = -1
        elif op == "resume":
            db["pause"] = now
        elif op == "manual":
            if db["pause"]:
                raise HomeAssistantError("Pause zuerst beenden")
            db["manual"] = now + 600
            db["manual_start"] = now
        elif i == "manual":
            if op == "ack":
                db["manual"] = 0
            elif op == "extend" and 0 < db["manual"] <= now:
                db["manual"] = now + 60 * db["cfg"]["extra"]
                db["manual_start"] = now
        elif i in states:
            action(states[i], op, now, db["cfg"])
        update()

    async def browse(call):
        uid = call.context.user_id
        user = await hass.auth.async_get_user(uid) if uid else None
        if not user or not user.is_admin:
            raise HomeAssistantError("Administrator erforderlich")
        if call.data.get("tablets"):
            return {"devices": {browser: device.name_by_user or device.name or browser
                    for device in dr.async_get(hass).devices.values()
                    if not device.disabled_by
                    for domain, browser in device.identifiers if domain == "browser_mod"}}
        location = call.data.get("location")
        if location and not location.startswith("media-source://"):
            raise HomeAssistantError("Ungültige Medienquelle")
        result = await media_source.async_browse_media(hass, location)
        return {"children": [dict(title=x.title, media_content_id=x.media_content_id,
                                 media_class=x.media_class, media_content_type=x.media_content_type,
                                 can_expand=x.can_expand, can_play=x.can_play)
                             for x in result.children or []]}

    await panel_custom.async_register_panel(hass, DOMAIN, "lm-panel",
        sidebar_title="Lüftungsmanager", sidebar_icon="mdi:weather-windy",
        module_url="/lueftung-panel.js?v=050", require_admin=False)
    hass.services.async_register(DOMAIN, "bedienen", command, schema=vol.Schema({
        vol.Required("op"):vol.In(["room","settings","delete","reset","order","test","manual","pause","resume","ack","extend"]),
        vol.Optional("id"):str, vol.Optional("data"):dict}))
    hass.services.async_register(DOMAIN, "browse", browse,
        schema=vol.Schema({vol.Optional("location"): str, vol.Optional("tablets"): bool}),
        supports_response=SupportsResponse.ONLY)
    entry.async_on_unload(hass.bus.async_listen("state_changed", changed))
    entry.async_on_unload(async_track_time_interval(hass, update, timedelta(seconds=1)))
    entry.runtime_data = (tab, store, db)
    update()
    return True


async def async_unload_entry(hass, entry):
    tab, store, db = entry.runtime_data
    await tab.close()
    await store.async_save(db)
    hass.services.async_remove(DOMAIN, "bedienen")
    hass.services.async_remove(DOMAIN, "browse")
    frontend.async_remove_panel(hass, DOMAIN)
    hass.states.async_remove(ENTITY)
    return True
