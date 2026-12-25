# Handy-Drop

**Fotos und Videos am Windows-PC ins Fenster ziehen, per USB-Kabel landen sie direkt in der Fotos-App vom iPhone.**
Ohne Cloud, ohne iTunes-Sync, automatisch im passenden Format.

*English: drag photos and videos into a window on your Windows PC and they land in the iPhone's Photos app over USB,
converted if needed. The app and this guide are in German.*

![Handy-Drop beim Übertragen](docs/screenshot.png)

## Was es kann

- **Direkt in Fotos:** Eine kleine eigene iPhone-App legt alles in die Fotos-App. iCloud-Fotos kann anbleiben.
- **Passendes Format:** Was das iPhone schon kann, geht unverändert rüber. MKV wird möglichst nur umgepackt. WebM, AVI
  und Ähnliches werden zu HEVC, WebP und AVIF zu JPG oder PNG.
- **Turbo:** verkleinert große Videos vorher auf der Grafikkarte, damit weniger durchs Kabel muss.
- **Nur dein iPhone:** Beim ersten Mal wird gefragt, danach spricht Handy-Drop kein anderes Gerät mehr an.
- **Kabel raus?** Handy-Drop macht weiter, sobald das iPhone wieder dran ist. Halbe Dateien landen nie in Fotos.

## Was du brauchst

- Windows 10 oder 11
- iPhone mit iOS 17 oder neuer und ein USB-Kabel, das Daten überträgt
- eine Apple-ID, die kostenlose reicht
- diese Programme:

| Programm | Wofür | Installieren |
|---|---|---|
| Python 3.11 oder neuer | darauf läuft Handy-Drop | `winget install Python.Python.3.13` |
| FFmpeg | Videos umwandeln | `winget install Gyan.FFmpeg` |
| iTunes | USB-Treiber fürs iPhone | `winget install Apple.iTunes` |
| [iloader](https://github.com/nab138/iloader/releases/latest) | spielt die iPhone-App auf | herunterladen und installieren |

Die `winget`-Befehle gibst du in PowerShell ein.

## Einrichten (einmalig)

### 1. Am PC

1. Oben auf dieser Seite **Code → Download ZIP** klicken und das ZIP entpacken.
2. **`Handy-Drop.bat`** doppelklicken. Beim ersten Start lädt es alles Nötige herunter, das dauert ein paar Minuten.

### 2. iPhone-App aufspielen

Windows darf per Kabel nicht in die Fotos-App schreiben. Deshalb braucht das iPhone die kleine App `Handy-Drop.ipa`.

1. iPhone anstecken, entsperren und auf „Vertrauen“ tippen.
2. In iloader mit der Apple-ID anmelden und das iPhone auswählen.
3. **IPA importieren** klicken und `Handy-Drop.ipa` aus dem entpackten Ordner auswählen.

### 3. Am iPhone erlauben

1. **Einstellungen → Datenschutz & Sicherheit → Entwicklermodus** einschalten. Das iPhone startet dabei neu.
2. **Einstellungen → Allgemein → VPN und Geräteverwaltung** öffnen und deiner Apple-ID vertrauen.
3. Handy-Drop öffnen und den Zugriff auf Fotos erlauben.

<img src="docs/iphone.png" width="220" alt="Die Handy-Drop-App auf dem iPhone">

## Benutzen

1. iPhone anstecken und entsperren.
2. Am iPhone Handy-Drop öffnen und offen lassen.
3. Am PC Fotos, Videos oder ganze Ordner ins Fenster ziehen.
4. Steht bei einer Datei **In Fotos**, ist sie fertig. Bei „Auf dem iPhone“ musst du nur noch die App am iPhone öffnen.

**Nach 7 Tagen** läuft die App mit einer kostenlosen Apple-ID ab. Spiel sie dann in iloader einfach nochmal auf.

## Turbo

Der Knopf **Turbo** oben rechts rechnet große Videos vor dem Senden auf 720p mit 30 Bildern pro Sekunde herunter.
Sie sind schneller drüben, sehen aber schlechter aus. Das Original am PC bleibt unverändert.

- Braucht eine NVIDIA-Grafikkarte. Ohne sie ändert der Knopf nichts.
- Lohnt sich das Verkleinern nicht, geht das Original rüber. Fotos werden nie verkleinert.

Gemessen mit iPhone 16 und RTX 4060 Ti: ein Clip mit 305 MB (Full HD, 60 Mbit/s) in 5,5 statt 11,1 Sekunden.
Ohne Turbo ist bei USB-2-iPhones das Kabel die Grenze, in den Messungen waren das höchstens rund 33 MB/s.

## Wenn etwas klemmt

| Problem | Lösung |
|---|---|
| „Warte auf dein iPhone“ | Kabel und iTunes prüfen, iPhone entsperren und „Vertrauen“ antippen. Manche Kabel laden nur. |
| „Die App fehlt auf dem iPhone“ | `Handy-Drop.ipa` in iloader aufspielen. |
| iloader: höchstens 3 Apps | Mit kostenloser Apple-ID sind nur 3 selbst aufgespielte Apps erlaubt, auch abgelaufene zählen. Lösch eine davon. |
| iloader: Fehler `-29004` | In den iloader-Einstellungen den Anisette-Zustand zurücksetzen und neu anmelden. |
| App am iPhone geht nicht mehr auf | Die 7 Tage sind um, in iloader nochmal aufspielen. |
| Neues iPhone | Handy-Drop schließen, `config.json` im Ordner löschen und neu starten. |
| Bei „Ist das dein iPhone?“ falsch geklickt | Bei „Nein“ Handy-Drop neu starten, bei „Ja“ `config.json` löschen. |

## Datenschutz

Handy-Drop lädt deine Dateien nirgendwo hoch und braucht keine Zugangsdaten. Deine Apple-ID gibst du nur in iloader ein.
In `config.json` stehen auf deinem PC nur die Geräte-ID deines iPhones und ob Turbo an ist.

## Für Entwickler

| Datei | Aufgabe |
|---|---|
| `app.py` | Oberfläche (PySide6) |
| `handydrop.py` | umwandeln und übertragen (FFmpeg, [pymobiledevice3](https://github.com/doronz88/pymobiledevice3)) |
| `ios/App.swift` | iPhone-App |
| `ios/build.sh`, `ios/test.sh` | iPhone-App ohne Xcode-Projekt bauen und im Simulator testen |

Tests am PC, ohne iPhone:

```powershell
.venv\Scripts\python -m unittest -v test_handydrop
```

GitHub Actions baut die iPhone-App bei jeder Änderung in `ios/` und legt sie in den Branch `app`.

## Lizenz

[GPL-3.0](LICENSE): Du darfst den Code benutzen, ändern und weitergeben. Gibst du ihn weiter, auch verändert, muss
der Quellcode wieder unter derselben Lizenz dabei sein.

Handy-Drop ist ein privates Projekt und hat nichts mit Apple zu tun.
