import sys, unittest, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'custom_components'/'lueftungsmanager'))
from engine import *
from tablet import cards, Tablet, Outputs
CHIME="https://example.org/chime.wav"
DEFAULT=dict(DEFAULT,player="media_player.example",browser="example",tts="tts.example",chime=CHIME)


class Cases(unittest.TestCase):
    def test_migration(self):
        db=dict(cfg={"sound":False,"repeat":51},rooms={"x":{"temp":"sensor.abc"}},manual=5)
        migrate(db)
        self.assertTrue(db["cfg"]["speech"])
        self.assertEqual(db["cfg"]["repeat"],51)
        self.assertFalse(db["cfg"]["sound"])
        self.assertEqual(db["rooms"]["x"],dict(temp="sensor.abc",humidity="",doors=[]))
        copy=json.loads(json.dumps(db))
        migrate(db)
        self.assertEqual(db,copy)

    def test_symbols(self):
        r={"contacts":{"binary_sensor.terrassentur":True,"binary_sensor.fenster":False}}
        db=dict(cfg={},rooms={"room":r})
        migrate(db)
        self.assertEqual(r["doors"],["binary_sensor.terrassentur"])
        r["doors"]=["binary_sensor.fenster"]
        migrate(db)
        self.assertEqual(r["doors"],["binary_sensor.fenster"])
        self.assertEqual(sleep_contacts(db["rooms"]),["binary_sensor.terrassentur"])

    def test_humidity(self):
        for raw in ("unknown","NaN","unavailable",101,-1,None):
            self.assertIsNone(humidity(raw,"%",0,5))
        self.assertEqual(humidity("48.6","%",1,5),48.6)
        self.assertIsNone(humidity(44,"%",301,5))

    def setUp(self):
        self.s = {}
        self.c = DEFAULT.copy()

    def run_at(self,t,o=8,i=21,a="on",b="off",block=""):
        return evaluate(self.s,dict(a=a,b=b),self.c,o,i,t,block)

    def test_bounds(self):
        for o,i,v in [(17.9,22,False),(18,21,True),(25,20,True),(26,26,False),
                      (26,27,True),(26,25,False),(20,None,False),(None,20,False)]:
            self.assertEqual(decide(self.c,o,i),v)

    def test_sensor(self):
        for v in ("unknown","NaN","inf",90,None):
            self.assertIsNone(temperature(v,"°C",0,10))
        self.assertIsNone(temperature(21,"°C",601,10))
        self.assertEqual(temperature(68,"°F",10,10),20)

    def test_stable(self):
        self.run_at(0,20)
        self.run_at(3)
        self.run_at(62,20)
        self.assertEqual(self.run_at(125),"Dauerlüften")
        self.assertEqual(self.run_at(245),"Stoßlüften")
        self.run_at(260,20)
        self.assertEqual(self.run_at(380,20),"Dauerlüften")
        self.assertEqual(self.run_at(381,None),"Stoßlüften")

    def test_windows(self):
        self.run_at(1)
        self.run_at(100,b="on")
        self.assertEqual(self.run_at(601,a="off",b="on"),"Warnung")
        self.assertEqual(self.run_at(602,a="off"),"Geschlossen")
        self.assertFalse(self.s)
        self.assertEqual(self.run_at(603),"Stoßlüften")

    def test_restart(self):
        self.run_at(10)
        self.s=json.loads(json.dumps(self.s))
        self.assertEqual(self.run_at(700),"Warnung")
        for t in (700,1300):
            action(self.s,"extend",t,self.c)
            self.assertEqual(self.run_at(t+599),"Stoßlüften")
            self.assertEqual(self.run_at(t+600),"Warnung")

    def test_ack(self):
        self.run_at(0)
        action(self.s,"ack",610,self.c)
        self.assertEqual(self.run_at(710,a="unknown",block="Pausiert"),"Quittiert")
        self.assertEqual(self.run_at(800),"Quittiert")
        self.run_at(810,a="off")
        self.assertEqual(self.run_at(820),"Stoßlüften")

    def test_pause(self):
        self.run_at(10)
        self.run_at(30,block="Pausiert")
        self.run_at(5000)
        self.assertEqual(self.s["end"],5600)
        self.c["minutes"]=1
        self.assertEqual(self.run_at(5100),"Warnung")

    def test_edit(self):
        self.run_at(0)
        old=dict(contacts={"a":True},temp="")
        new=dict(contacts={"a":True,"c":False},temp="x",enabled=False)
        edit(self.s,old,new,{"a":"on"})
        self.assertEqual(self.s["end"],600)
        self.assertEqual(sleep_contacts({"x":new}),["a"])
        del new["contacts"]["a"]
        edit(self.s,old,new,{"c":"on"})
        self.assertFalse(self.s)

    def test_unknown(self):
        self.assertEqual(self.run_at(0,a="unknown"),"Kontakt unklar")
        self.run_at(1)
        self.assertEqual(self.run_at(620,a="unknown"),"Warnung")

    def test_popup(self):
        w={k:dict(name=k,values={"a":"on"},inside=21) for k in ("bad","kind")}
        self.assertEqual(len(cards(w,8,self.c)["cards"]),5)
        parts=cards(w,8,self.c)["cards"]
        keys=parts[1]["cards"]+parts[3]["cards"]+[parts[-1]]
        self.assertEqual([(k["tap_action"]["data"]["op"],k["tap_action"]["data"]["id"])
                          for k in keys],[("extend","bad"),("ack","bad"),("extend","kind"),
                                         ("ack","kind"),("pause","")])
        self.assertEqual(len({k["icon"] for k in keys}),3)
        self.assertTrue(all(k["show_icon"] and "border:" in k["card_mod"]["style"] for k in keys))


class Audio(unittest.IsolatedAsyncioTestCase):
    def tablet(self):
        import asyncio
        from types import SimpleNamespace
        self.calls=[]
        async def record(d,n,data,blocking):
            self.calls.append((n,data))
        return Tablet(SimpleNamespace(states=SimpleNamespace(get=lambda k:SimpleNamespace(
            state="0" if k.startswith("todo") else "75",attributes={})),
            services=SimpleNamespace(async_call=record),async_create_task=asyncio.create_task))

    async def test_switches(self):
        for sound,speech in [(False,False),(False,True),(True,False),(True,True)]:
            t=self.tablet()
            c=dict(DEFAULT,observe=False,sound=sound,speech=speech,message="Bitte prüfen",repeat=45)
            t.current=(c,{"manual":{"name":"Test"}},9)
            await t.sync()
            names=[n for n,_ in self.calls]
            self.assertEqual(names.count("speak"),int(speech))
            self.assertEqual(names.count("play_media"),int(sound))
            if speech:
                self.assertEqual(dict(self.calls)["speak"]["message"],"Bitte prüfen")
            if sound and speech:
                self.assertLess(names.index("play_media"),names.index("speak"))
            t.last-=44
            await t.sync()
            self.assertEqual(len(names),len(self.calls))
            t.last-=2
            await t.sync()
            self.assertEqual(sum(n=="speak" for n,_ in self.calls),2*int(speech))

    async def test_close_during_delay(self):
        import asyncio
        t=self.tablet()
        c=dict(DEFAULT,observe=False)
        t.update(c,{"manual":{"name":"Test"}},9)
        await asyncio.sleep(.05)
        t.update(c,{},9)
        await t.task
        self.assertNotIn("speak",dict(self.calls))
        self.assertIn("media_stop",dict(self.calls))

    async def test_observe(self):
        t=self.tablet()
        t.update(DEFAULT,{"manual":{"name":"Test"}},9)
        self.assertFalse(self.calls)

    async def test_one_signal(self):
        from types import SimpleNamespace
        calls=[]
        async def record(d,n,data,blocking):
            calls.append((n,data))
        h=SimpleNamespace(states=SimpleNamespace(get=lambda k:SimpleNamespace(
            state="0" if k.startswith("todo") else "75",attributes={})),
            services=SimpleNamespace(async_call=record))
        t=Tablet(h)
        w={k:dict(name=k,values={"a":"on"},inside=21) for k in ("bad","kind")}
        t.current=(dict(DEFAULT,observe=False),w,8)
        await t.sync()
        await t.sync()
        self.assertEqual([x["media_content_id"] for n,x in calls if n=="play_media"],[CHIME])
        t.current=(DEFAULT,{},8)
        await t.sync()
        self.assertIn("close_popup",[n for n,x in calls])


    async def test_multiple_outputs(self):
        import asyncio
        from types import SimpleNamespace
        h = self.tablet().hass
        levels = {f"media_player.p{i}": i/10 for i in range(1,5)}
        h.states.get = lambda k: SimpleNamespace(state="65", attributes={"volume_level": levels.get(k)})
        out = Outputs(h)
        cfg = dict(DEFAULT, observe=False, browser="a,b", player=",".join(levels),
                   screen="switch.one,switch.two", foreground=",button.two",
                   volume_helper="input_number.volume", speech=False)
        async def send(w):
            out.update(cfg, w, 10)
            await asyncio.gather(*(x.task for x in out.workers.values() if x.task))
        warning = {"manual":{"name":"Test"}}
        await send(warning)
        await send(warning)
        def events(name):
            return [d for n,d in self.calls if n==name]
        self.assertEqual([x["browser_id"] for x in events("popup")], [["a"],["b"]])
        self.assertEqual([x["entity_id"] for x in events("press")], ["button.two"])
        self.assertEqual([x["entity_id"] for x in events("play_media")], list(levels))
        await send({})
        self.assertEqual(len(events("close_popup")),2)
        self.assertEqual({x["entity_id"]:x["volume_level"] for x in events("volume_set")},levels)
        cfg.update(sound=False,speech=True)
        await send(warning)
        self.assertEqual([x["media_player_entity_id"] for x in events("speak")],list(levels))
        await out.close()

    async def test_preview_isolated(self):
        import asyncio
        h = self.tablet().hass
        out = Outputs(h)
        cfg = dict(DEFAULT, observe=True, browser="a,b", player="", speech=False)
        task = asyncio.create_task(out.preview(cfg))
        await asyncio.sleep(.02)
        out.cancel_test.set()
        self.assertFalse(await task)
        self.assertTrue(cfg["observe"])
        self.assertEqual([d["tag"] for n,d in self.calls if n=="popup"],["lm-test"]*2)
        self.assertEqual(sum(n=="close_popup" for n,_ in self.calls),2)
        self.assertTrue(await out.preview(dict(cfg,browser="")))

    async def test_independent_players(self):
        import asyncio
        h = self.tablet().hass
        async def record(d,n,data,blocking):
            if data.get("entity_id")=="media_player.offline":
                raise RuntimeError
            self.calls.append((n,data))
        h.services.async_call=record
        out=Outputs(h)
        cfg=dict(DEFAULT,observe=False,player="media_player.offline,media_player.ok",speech=False,popup=False)
        out.update(cfg,{"manual":{"name":"Test"}},10)
        await asyncio.gather(*(w.task for w in out.workers.values()))
        self.assertIn("offline",out.error)
        self.assertEqual(dict(self.calls)["play_media"]["entity_id"],"media_player.ok")
        await out.close()

if __name__=="__main__":
    unittest.main()
