# Restore the "True" Sound of Classic PC Games

If you are playing a game from the DirectSound era (late '90s to mid-2000s) on modern Windows, **it probably sounds flat and lifeless.** Ever since Windows Vista, Microsoft stripped out the hardware audio layer these games relied on. This means legendary titles are forced into a generic "flat" stereo mode, missing the precise 3D positioning and immersive environmental echoes (EAX) that made them sound amazing back in the day.

**This tool is a "one-and-done" fix that restores:**
* **Full EAX Support:** Re-enables all hardware-accelerated effects (reverb, occlusion, and echoes).
* **True 3D Spatial Audio:** Uses modern HRTF to let you hear exactly where a sound is coming from (optimized for headphones).
* **Original Sound Quality:** Bypasses modern Windows limitations to bring back the intended audio engine of the 2000s.

# deploy_hrtf

Sets up DSOAL + OpenAL Soft + SADIE KU100 HRTF for legacy DirectSound games - DS3D, EAX 1 through 4, anything that goes through `dsound.dll`. NFS Undercover is what I wrote it for, but it works on the rest of that era. Works on Windows, and on Linux for games running under Wine or Proton.

Headphones only. The `alsoft.ini` it writes configures OpenAL Soft for stereo HRTF output; on speakers it would sound wrong.

Default HRTF profile is SADIE KU100 at 48 kHz - generally rated the best general-purpose dataset. To swap, drop a different `.mhr` into the game folder and set `default-hrtf =` in its `alsoft.ini` to the new file name (without `.mhr`).

## Usage

Needs Python 3.8 or newer. Most Linux distros already have it; on Windows, get it from [python.org](https://www.python.org/downloads/). Stdlib only, no `pip install` needed.

```
python deploy_hrtf.py "C:\Games\NFS Undercover"
python deploy_hrtf.py "C:\Games\NFS Undercover" --exe-hint nfs
python3 deploy_hrtf.py ~/Games/NFSU2
```

Point it at the folder with the game's `.exe`. If there are several (game + launcher + crash reporter), the largest one wins by default - pass `--exe-hint <substring>` to override. Re-run it any time to update to the latest DSOAL build.

If the game is under `C:\Program Files`, run it from an administrator terminal so it can write there.

## Windows: disable any OS-level spatial audio first

Windows Sonic, Dolby Atmos for Headphones, DTS Headphone:X, Razer Surround - turn them all off. OpenAL Soft is already doing the HRTF rendering; stacking another HRTF pass on top of it smears the output and wrecks positional cues.

Right-click the speaker tray icon → Spatial sound → Off.

## Linux: make Wine load the game's dsound.dll

Wine and Proton have their own built-in `dsound.dll` and ignore the one in the game folder unless the game is started with `WINEDLLOVERRIDES="dsound=n,b"` (native first, Wine's built-in as fallback). It's an environment variable for that launch only - nothing in the Wine prefix or registry changes.

- **Steam (Proton):** right-click the game → Properties → Launch Options:
  `WINEDLLOVERRIDES="dsound=n,b" %command%`
- **Wine:** start it from the game folder with
  `WINEDLLOVERRIDES="dsound=n,b" wine game.exe`
  (put `WINEPREFIX=...` in front if the game has its own prefix; the script prints the exact command for your game)
- **Heroic, Lutris, Bottles:** add the environment variable `WINEDLLOVERRIDES` with the value `dsound=n,b` in the game's settings.

If you already override other DLLs, combine them: `WINEDLLOVERRIDES="dsound,dinput8=n,b"`. Same as on Windows, turn off any system-wide virtual surround (EasyEffects etc.).

The script prints these instructions at the end when it runs on Linux.

## What it does

1. Reads the game `.exe`'s PE header to determine 32-bit vs 64-bit.
2. Downloads the SADIE HRTF pack and the newest DSOAL build from `kcat/dsoal`. DSOAL ships its own OpenAL Soft build as `dsoal-aldrv.dll`, so there's no separate OpenAL Soft download.
3. Copies `dsound.dll`, `dsoal-aldrv.dll` and `sadie_ku100_stereo_48000_dataset.mhr` next to the `.exe`, and writes an `alsoft.ini` whose `hrtf-paths` points at that folder.

If the game already had a `dsound.dll` that isn't DSOAL's (some mod loaders use that name), it's kept as `dsound.dll.bak`. To undo, delete those four files and rename the `.bak` back if there is one.

## Caveat - upstream packaging

The release assets on `kcat/dsoal` aren't stable. They've already shifted once: a flat `DSOAL.zip` → an outer wrapper around `DSOAL_rNNN.zip` where the build number changes every CI run. The script handles both, but if the packaging changes again `find_dsoal()` will need tweaking.

---

## Credits & Acknowledgments

Credits to the authors of the software referenced:
* **[kcat (Chris Robinson)](https://github.com/kcat)** - For the tireless work on **OpenAL Soft** and **DSOAL**. Without these projects, 3D audio in legacy PC games would be effectively dead on modern systems.
* **SADIE** - For the [SADIE KU100 HRTF dataset](https://www.york.ac.uk/c2pe/resources/sadie-database/ku100-hrtf-database/), widely considered one of the best general-purpose profiles for headphone spatialization.
