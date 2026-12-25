# Handy-Drop

**Drag photos and videos into a window on your Windows PC and they land right in the Photos app on your iPhone, over USB.**
No cloud, no iTunes sync, converted automatically if needed.

![Handy-Drop while transferring](docs/screenshot.png)

> The app itself is currently in **German**. Button names below are shown as *German (English)*.

## Features

- **Straight into Photos:** a small companion app on the iPhone saves everything to the Photos app. iCloud Photos can stay on.
- **The right format:** files the iPhone can already handle are sent unchanged. MKV is only repackaged when possible.
  WebM, AVI and similar become HEVC, WebP and AVIF become JPG or PNG.
- **Turbo:** shrinks large videos on the graphics card first, so less data has to go through the cable.
- **Only your iPhone:** Handy-Drop asks once, and after that it doesn't talk to any other device.
- **Cable unplugged?** Handy-Drop continues as soon as the iPhone is back. Incomplete files never end up in Photos.

## What you need

- Windows 10 or 11
- an iPhone with iOS 17 or newer and a USB cable that transfers data
- an Apple ID, a free one is enough
- these programs:

| Program | What for | Install |
|---|---|---|
| Python 3.11 or newer | runs Handy-Drop | `winget install Python.Python.3.13` |
| FFmpeg | converts videos | `winget install Gyan.FFmpeg` |
| iTunes | USB driver for the iPhone | `winget install Apple.iTunes` |
| [iloader](https://github.com/nab138/iloader/releases/latest) | installs the iPhone app | download and install |

Run the `winget` commands in PowerShell.

## Setup (once)

### 1. On the PC

1. Click **Code → Download ZIP** at the top of this page and unzip it.
2. Double-click **`Handy-Drop.bat`**. The first start downloads everything it needs, which takes a few minutes.

### 2. Install the iPhone app

Windows can't write to the Photos app over USB. That's why the iPhone needs the small app `Handy-Drop.ipa`.

1. Connect the iPhone, unlock it and tap **Trust**.
2. Sign in to iloader with your Apple ID and select your iPhone.
3. Click **Import IPA** and choose `Handy-Drop.ipa` from the unzipped folder.

### 3. Allow it on the iPhone

1. Turn on **Settings → Privacy & Security → Developer Mode**. The iPhone restarts.
2. Open **Settings → General → VPN & Device Management** and trust your Apple ID.
3. Open Handy-Drop and allow access to Photos.

<img src="docs/iphone.png" width="220" alt="The Handy-Drop app on the iPhone">

## How to use it

1. Connect the iPhone and unlock it.
2. Open Handy-Drop on the iPhone and keep it open.
3. Drag photos, videos or whole folders into the window on the PC.
4. The first time, Handy-Drop asks *Ist das dein iPhone?* (Is this your iPhone?). Click *Ja, das ist meins* (Yes, that's mine).
5. A file is done when it says *In Fotos* (In Photos). If it says *Auf dem iPhone* (On the iPhone), just open the app on
   the iPhone.

**After 7 days** the app expires if you use a free Apple ID. Simply install it again with iloader.

## Turbo

The **Turbo** button at the top right scales large videos down to 720p at 30 frames per second before sending.
They arrive faster but look worse. The original on your PC stays unchanged.

- Needs an NVIDIA graphics card. Without one, the button changes nothing.
- If shrinking wouldn't save time, the original is sent. Photos are never shrunk.

Measured with an iPhone 16 and an RTX 4060 Ti: a 305 MB clip (Full HD, 60 Mbit/s) took 5.5 instead of 11.1 seconds.
Without Turbo, the cable is the limit on USB 2 iPhones. The most we measured was about 33 MB/s.

## Troubleshooting

| Problem | Solution |
|---|---|
| *Warte auf dein iPhone* (Waiting for your iPhone) | Check the cable and iTunes, unlock the iPhone and tap **Trust**. Some cables only charge. |
| *Die App fehlt auf dem iPhone* (The app is missing on the iPhone) | Install `Handy-Drop.ipa` with iloader. |
| iloader: maximum number of apps reached | A free Apple ID allows only 3 sideloaded apps, and expired ones count too. Delete one of them. |
| iloader: error `-29004` | Reset the anisette state in the iloader settings and sign in again. |
| The iPhone app no longer opens | The 7 days are over. Install it again with iloader. |
| You have a new iPhone | Close Handy-Drop, delete `config.json` in its folder and start it again. |
| Wrong answer to *Ist das dein iPhone?* | If you clicked *Nein* (No), restart Handy-Drop. If you clicked *Ja* (Yes), close it, delete `config.json` and start it again. |

## Privacy

Handy-Drop doesn't upload your files anywhere and doesn't need any login. You only enter your Apple ID in iloader.
`config.json` stays on your PC and only contains your iPhone's device ID and whether Turbo is on.

## For developers

| File | Purpose |
|---|---|
| `app.py` | user interface (PySide6) |
| `handydrop.py` | conversion and transfer (FFmpeg, [pymobiledevice3](https://github.com/doronz88/pymobiledevice3)) |
| `ios/App.swift` | iPhone app |
| `ios/build.sh`, `ios/test.sh` | build the iPhone app without an Xcode project and test it in the simulator |

Run the tests on the PC, no iPhone needed:

```powershell
.venv\Scripts\python -m unittest -v test_handydrop
```

GitHub Actions builds the iPhone app on every change in `ios/` and puts it in the `app` branch.

## License

[GPL-3.0](LICENSE): you may use, change and share the code. If you pass it on, changed or not, the source code has to
come with it under the same license.

Handy-Drop is a hobby project and is not affiliated with Apple.
