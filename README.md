# Handy-Drop

Fotos und Videos am Windows-PC ins Fenster ziehen, per USB-C-Kabel landen sie auf dem iPhone 16.

![Handy-Drop beim Übertragen](docs/screenshot.png)

- **Automatisch passendes Format:** Was das iPhone schon kann, geht unverändert rüber. MKV wird nach Möglichkeit
  nur umgepackt, WebM, AVI und Ähnliches werden zu HEVC umgewandelt (mit der Grafikkarte, wenn möglich).
- **Nur dein iPhone:** Beim ersten Mal wird gefragt und das Gerät gemerkt. Andere Handys werden nicht angesprochen.
- **Kabel raus?** Die Übertragung wird wiederholt, halbe Dateien landen nie in Fotos.

> **Stand:** Mit simuliertem iPhone getestet. Der Test mit einem echten iPhone 16 steht noch aus.

## Starten

Du brauchst Windows, [Python 3.11+](https://www.python.org/), FFmpeg und iTunes (wegen des USB-Treibers).

```powershell
winget install Gyan.FFmpeg
```

Dann `Handy-Drop.bat` doppelklicken. Beim ersten Start richtet sich alles selbst ein.

## iPhone einmalig einrichten

Windows kann per Kabel nicht direkt in die Fotos-App schreiben. Die Dateien landen deshalb kurz im VLC-Ordner,
und eine Automation sichert sie in Fotos, sobald du das Kabel abziehst.

1. **VLC** aus dem App Store installieren.
2. iPhone anstecken, entsperren, auf „Vertrauen“ tippen und ein kurzes Video senden.
3. Kurzbefehle → Automation → Neu → **Ladegerät** → „Ist getrennt“ → **Sofort ausführen**.
4. Aktionen: **Ordnerinhalt abrufen** (Auf meinem iPhone → VLC → Handy-Drop), dann **Mit jedem wiederholen**
   und darin **In Fotoalbum sichern**.
5. Wenn das Video in Fotos auftaucht: am Ende **Dateien löschen** mit dem Ordnerinhalt ergänzen und
   „Vor dem Löschen bestätigen“ ausschalten.

## Tempo

Das iPhone 16 und 16 Plus haben USB 2, realistisch sind grob 30–40 MB/s. Die Pro-Modelle können mit passendem
Kabel USB 3.

## Tests

```powershell
.venv\Scripts\python -m unittest -v test_handydrop
```

Aufbau: `handydrop.py` wandelt um und überträgt, `app.py` ist die Oberfläche.
