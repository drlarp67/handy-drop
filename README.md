# Handy-Drop

Fotos und Videos am Windows-PC ins Fenster ziehen, per USB-C-Kabel landen sie auf dem iPhone 16.

![Handy-Drop beim Übertragen](docs/screenshot.png)

- **Automatisch passendes Format:** Was das iPhone schon kann, geht unverändert rüber. MKV wird nach Möglichkeit
  nur umgepackt, WebM, AVI und Ähnliches werden zu HEVC umgewandelt (mit der Grafikkarte, wenn möglich).
- **Nur dein iPhone:** Beim ersten Mal wird gefragt und das Gerät gemerkt. Andere Handys werden nicht angesprochen.
- **Kabel raus?** Die Übertragung wird wiederholt, halbe Dateien tauchen nie im Ordner auf.

## Starten

Du brauchst Windows, [Python 3.11+](https://www.python.org/), FFmpeg und iTunes (wegen des USB-Treibers).

```powershell
winget install Gyan.FFmpeg
```

Dann `Handy-Drop.bat` doppelklicken. Beim ersten Start richtet sich alles selbst ein.

## iPhone einrichten

Windows darf per Kabel nicht direkt in die Fotos-App schreiben. Deshalb gibt es eine kleine eigene iPhone-App
(`ios/App.swift`): Der PC schickt die Dateien in ihren Ordner, und sie legt beim Öffnen alles in Fotos.
iCloud-Fotos kann dabei anbleiben.

1. In [iloader](https://github.com/nab138/iloader) anmelden, **IPA importieren** und `Handy-Drop.ipa` auswählen.
   In Handy-Drop zeigt **iPhone einrichten** die Datei direkt im Ordner.
2. Am iPhone den Entwicklermodus einschalten und unter „VPN und Geräteverwaltung“ der eigenen Apple-ID vertrauen.
3. Handy-Drop am iPhone öffnen und den Zugriff auf Fotos erlauben.

Mit kostenloser Apple-ID läuft die App nach 7 Tagen ab. Dann in iloader einfach nochmal aufspielen.
Handy-Drop selbst braucht keine Apple-ID.

`Handy-Drop.ipa` (Branch `app`) gehört neben `Handy-Drop.bat`.
GitHub Actions baut die App und testet sie im Simulator (`ios/build.sh`, `ios/test.sh`).

## Tempo

Das iPhone 16 hat USB 2, gemessen kommen höchstens rund 33 MB/s durchs Kabel, zeitweise bremst das iPhone selbst
deutlich darunter. Kleine Dateien gehen deshalb zu viert gleichzeitig rüber, und umgewandelt wird nebenher.

**Turbo** (Knopf oben) verkleinert dicke Videos vorher auf 720p mit 30 Bildern, komplett auf der NVIDIA-Karte.
Gemessen: 305 MB (Full HD, 60 Mbit/s) in 5,5 statt 11,7 Sekunden. Würde das Verkleinern länger dauern als das Senden,
geht das Original rüber. Fotos bleiben immer original. Ohne NVIDIA-Karte ändert Turbo nichts.

## Tests

```powershell
.venv\Scripts\python -m unittest -v test_handydrop
```

Aufbau: `handydrop.py` wandelt um und überträgt, `app.py` ist die Oberfläche.
