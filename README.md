# Lüftungsmanager für Home Assistant

[English guide](README.en.md) · [Änderungen](CHANGELOG.md)

Beim Öffnen eines Fensters entscheidet der Lüftungsmanager je Raum, ob eine Erinnerung sinnvoll ist. Ein Seitenleisten-Panel zeigt offene Türen und Fenster, Restzeiten und Warnungen. Die Auswertung läuft in Home Assistant. Sie steuert weder Fenster noch Heizungen.

Unter **Räume → Räume sortieren** die Reihenfolge mit den Pfeilen ändern und speichern. Sie gilt für alle Geräte. Warnungen stehen in der Übersicht weiter vorne. Raum- und Einstellungskarten sind pro Reihe gleich hoch.

## Installation

1. Sichere Home Assistant. Bei einer älteren, individuell angepassten Installation zuerst die Hinweise zur Umstellung unten lesen.
2. Unter **Einstellungen → Marketplace → Über Link hinzufügen** das GitHub-Repository `Dayrusher/ha-lueftungsmanager` als Integration hinzufügen und herunterladen. Dafür ist eine GitHub-Verbindung erforderlich. Die Verfügbarkeit über den Link ist unabhängig von der Aufnahme in den allgemeinen Katalog.
3. Alternativ den Ordner `custom_components/lueftungsmanager` aus dem Quellarchiv nach `/config/custom_components/lueftungsmanager` kopieren. Die manifest.json muss direkt darin liegen.
4. Home Assistant neu starten. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach **Lüftungsmanager** suchen.
5. In der Seitenleiste **Lüftungsmanager → Einstellungen** öffnen. Außentemperatur auswählen. Der Beobachtungsmodus unterdrückt externe Ausgaben während der Einrichtung.

## Erster Raum

Unter **Räume → Raum hinzufügen** Namen eingeben, mindestens einen binären Öffnungskontakt auswählen und speichern. Der Zustand `on` bedeutet offen. Für jeden Kontakt lassen sich **Symbol → Fenster/Tür** und **Schlafprüfung** separat wählen. Das Symbol beeinflusst nur Darstellung und Zählung. Temperatur und Luftfeuchtigkeit sind optional. Feuchte wird nur angezeigt.

**Beispiel** Bei 12 °C außen beginnt der Zehn-Minuten-Timer. Ein zweites offenes Fenster im selben Raum setzt ihn nicht zurück. Nach Ablauf kann man verlängern oder bis zum vollständigen Schließen quittieren. Ein unbekannter Kontakt gilt nicht als geschlossen. Der manuelle Zehn-Minuten-Button hat einen eigenen Timer. Eine wohnungsweite Pause endet nach zwölf Stunden oder per Tastendruck.

| Außen | Standardverhalten |
|---|---|
| Unter 18 °C | Stoßlüften |
| 18 bis 25 °C einschließlich | Dauerlüften |
| Über 25 °C | Dauerlüften nur bei kühlerer Außenluft |
| Temperatur innen oder außen fehlt, ist ungültig oder zu alt | Stoßlüften |

Änderungen müssen standardmäßig 120 Sekunden stabil sein. Ungültige Temperaturen sperren Dauerlüften sofort. Zeiten, Grenzen und Messwertalter sind über die Oberfläche änderbar.

## Ausgabeziele und Datenschutz

Unter **Einstellungen → Ausgabeziele** beliebig viele Tablets und Media Player getrennt hinzufügen. Pro Tablet sind Bildschirm und Vordergrund optional. Der Lautstärkehelfer gilt für alle Player mit lesbarer Lautstärke. Die vorherigen Werte werden einzeln wiederhergestellt. Unter **Erweiterte Einstellungen** lassen sich Vorrang und Stummschaltung festlegen.

**Benachrichtigung testen** verwendet die aktuelle Auswahl ohne Speichern, auch im Beobachtungsmodus. Die Ausgabe kann laufende Wiedergaben unterbrechen. Aktive Warnungen und Vorrangregeln sperren den Test. Test-Popups schließen nach der Ausgabe automatisch. Für den Warnton eine Audiodatei im Medienbrowser auswählen oder eine erreichbare URL verwenden.

- Das Panel funktioniert ohne Tablet. Für ein gemeinsames Popup Browser Mod installieren und die Browser-ID eintragen. Card Mod ergänzt die farbigen Schaltflächen.
- Für den Warnton einen Media Player und eine von ihm erreichbare URL einer eigenen Audiodatei angeben. Optional einen Lautstärkehelfer in Prozent, einen Bildschirm-Schalter und eine Taste für den Vordergrund auswählen bzw. eintragen.
- Für deutsche Ansagen eine kompatible TTS-Entität eintragen. Ein externer Dienst kann den Ansagetext erhalten. Bei beiden aktiven Ausgaben folgt die Ansage nach zwei Sekunden, die nächste Wiederholung nach weiteren 30 Sekunden. Beobachtungsmodus erst nach Prüfung der Ziele ausschalten.
- Eine optionale To-do-Liste mit offenen Warnungen oder aktive Sperrentitäten unterdrücken die Ausgabe. Die Liste der für eine eigene Abendroutine ausgewählten Kontakte steht in `state_attr('sensor.lueftungsmanager', 'sleep')`. Eine Abendroutine ist nicht enthalten.
- Nur vertrauenswürdige lokale Benutzer zulassen. IDs, Texte und Einstellungen stehen in den Sensorattributen. Keine Kennwörter oder signierten URLs eintragen. Der Media Player sollte ausschließlich für Benachrichtigungen vorgesehen sein.

## Updates und Wiederherstellung

Die öffentliche Fassung startet ohne voreingestellte Geräte. Vor dem Wechsel von einer individuellen Fassung den bestehenden Code und die Home-Assistant-Konfiguration sichern. Zuerst Beobachtungsmodus aktivieren. Nach dem Wechsel Ausgabeziele, Lautstärkehelfer und Vorrangregeln neu eintragen. Die öffentliche Version enthält keine privaten Skripte oder Audiodateien. Für eine vollständige Wiederherstellung das private Home-Assistant-Backup verwenden. Ein Git-Checkout enthält keine gespeicherten Zuordnungen.

## Tests

`python -B test_manager.py` prüft die Logik und simulierte Ausgaben. `node --check custom_components/lueftungsmanager/panel.js` prüft die Syntax. Nach Installation einen Kontakt öffnen und schließen und die Anzeige kontrollieren. Die portable Fassung ist noch nicht auf allen Gerätekombinationen erprobt.
