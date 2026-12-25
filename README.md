# Handy-Drop

Fotos und Videos am Windows-PC ins Fenster ziehen, per USB-C-Kabel landen sie auf dem iPhone 16.

![Handy-Drop beim Übertragen](docs/screenshot.png)

- **Automatisch passendes Format:** Was das iPhone schon kann, geht unverändert rüber. MKV wird nach Möglichkeit
  nur umgepackt, WebM, AVI und Ähnliches werden zu HEVC umgewandelt (mit der Grafikkarte, wenn möglich).
- **Nur dein iPhone:** Beim ersten Mal wird gefragt und das Gerät gemerkt. Andere Handys werden nicht angesprochen.
- **Kabel raus?** Die Übertragung wird wiederholt, halbe Dateien tauchen nie im Ordner auf.

> **Stand:** Mit simuliertem iPhone getestet. Der Test mit einem echten iPhone 16 steht noch aus.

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

1. In Handy-Drop auf **iPhone einrichten** klicken, mit der eigenen Apple-ID anmelden, **Aufspielen**.
2. Am iPhone den Entwicklermodus einschalten und unter „VPN und Geräteverwaltung“ der eigenen Apple-ID vertrauen.
3. Handy-Drop am iPhone öffnen und den Zugriff auf Fotos erlauben.

Mit kostenloser Apple-ID läuft die App nach 7 Tagen ab. Ist sie älter als 5 Tage, erneuert Handy-Drop sie beim
nächsten Senden selbst. Das Passwort liegt im Windows-Passwortspeicher. Das Aufspielen macht `signer.exe`
(`signer/`, nutzt [isideload](https://github.com/nab138/isideload), die Bibliothek von iloader).

`Handy-Drop.ipa` (Branch `app`) und `signer.exe` (Branch `signer`) gehören neben `Handy-Drop.bat`.
GitHub Actions baut die App und testet sie im Simulator (`ios/build.sh`, `ios/test.sh`).

## Tempo

Das iPhone 16 und 16 Plus haben USB 2, realistisch sind grob 30–40 MB/s. Die Pro-Modelle können mit passendem
Kabel USB 3.

## Tests

```powershell
.venv\Scripts\python -m unittest -v test_handydrop
```

Aufbau: `handydrop.py` wandelt um und überträgt, `app.py` ist die Oberfläche.
