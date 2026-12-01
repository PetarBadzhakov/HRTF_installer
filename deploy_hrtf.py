#!/usr/bin/env python3
# Sets up DSOAL + the SADIE KU100 HRTF for a legacy DirectSound game, on
# Windows or under Wine/Proton on Linux. Originally written for NFS Undercover
# but works for anything that goes through dsound.dll.
#
# DSOAL replaces dsound.dll and sends the game's audio through OpenAL Soft
# (bundled with DSOAL as dsoal-aldrv.dll), which does the HRTF rendering.
#
# Usage: python deploy_hrtf.py "C:\Games\NFS Undercover"

import argparse
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path


# The SADIE HRTF pack lives as a stable file attachment under PenguinDOOM's
# 1.21.1 release tag. URL doesn't change across newer tags of that repo.
SADIE_URL = ("https://github.com/PenguinDOOM/Compiled-HRTF-for-OpenAL-Soft/"
             "files/6212099/Compiled_SADIE_HRTF.zip")
HRTF_NAME = "sadie_ku100_stereo_48000_dataset"
HRTF_FILE = HRTF_NAME + ".mhr"

DSOAL_RELEASES = "https://api.github.com/repos/kcat/dsoal/releases"

UA = "deploy-hrtf/2.0"

# hrtf-paths points at the game folder, where the .mhr goes. The trailing
# comma keeps OpenAL Soft's default search folders as well.
ALSOFT_INI = """\
[general]
channels = stereo
stereo-mode = headphones
stereo-encoding = hrtf
hrtf-mode = full
frequency = 48000
resampler = bsinc24
default-hrtf = {hrtf_name}
hrtf-paths = {hrtf_dir},
[reverb]
boost = 0
"""

LINUX_NOTE = """\
LINUX USERS: Wine and Proton use their own dsound.dll and ignore the one in
the game folder unless the game is started with WINEDLLOVERRIDES="dsound=n,b".

  Steam (Proton):  right-click the game > Properties > Launch Options:
                     WINEDLLOVERRIDES="dsound=n,b" %command%
  Wine:            cd "{folder}"
                   WINEDLLOVERRIDES="dsound=n,b" wine {exe}
                   (add WINEPREFIX=... in front if the game has its own prefix)
  Heroic, Lutris, Bottles:  in the game's settings, add the environment
                   variable WINEDLLOVERRIDES with the value dsound=n,b"""

# PE header machine field, as little-endian bytes: i386 (0x014C), x86-64 (0x8664).
MACHINE_BITS = {b"\x4c\x01": 32, b"\x64\x86": 64}


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except urllib.error.URLError as e:
        sys.exit(f"Download failed: {url}\n  {e}")


def download(url, dest):
    print(f"  > {url}")
    dest.write_bytes(http_get(url))


def unzip(zip_path, dest):
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)
    # DSOAL.zip wraps a DSOAL_rNNN.zip (NNN is the CI build number), so
    # unpack nested zips too.
    for inner in list(dest.rglob("*.zip")):
        unzip(inner, inner.with_suffix(""))


def find_file(folder, name):
    # Case-insensitive: Windows and Wine are, Linux filesystems aren't.
    name = name.lower()
    return next((p for p in folder.iterdir() if p.name.lower() == name), None)


def latest_dsoal():
    # DSOAL only publishes rolling CI builds. Look for the asset rather than
    # hardcoding the tag, in case the tag gets renamed.
    for release in json.loads(http_get(DSOAL_RELEASES)):
        for asset in release["assets"]:
            if asset["name"].lower() == "dsoal.zip":
                return release["tag_name"], asset["browser_download_url"]
    sys.exit("No DSOAL.zip in any kcat/dsoal release")


def find_dsoal(root, arch):
    # The archive has DSOAL/<arch> and DSOAL+HRTF/<arch>. Prefer the plain
    # one; the +HRTF one bundles HRTF data we don't use.
    folders = [dll.parent for dll in root.rglob(f"{arch}/dsound.dll")]
    plain = [f for f in folders if f.parent.name == "DSOAL"]
    for folder in plain + folders:
        if (folder / "dsoal-aldrv.dll").is_file():
            return folder
    sys.exit(f"No {arch} build in the DSOAL download - has its layout changed?")


def find_exe(folder, hint):
    exes = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".exe"]
    if hint:
        exes = [p for p in exes if hint.lower() in p.name.lower()]
    if not exes:
        what = f".exe matching '{hint}'" if hint else ".exe"
        sys.exit(f"No {what} in {folder}")
    # Largest .exe is almost always the actual game (vs launchers, updaters,
    # crash reporters which tend to be tiny).
    return max(exes, key=lambda p: p.stat().st_size)


def exe_bits(exe):
    with open(exe, "rb") as f:
        head = f.read(64 * 1024)
    pe = int.from_bytes(head[0x3C:0x40], "little")
    if head[:2] != b"MZ" or head[pe:pe + 4] != b"PE\0\0":
        sys.exit(f"{exe.name} isn't a Windows program")
    bits = MACHINE_BITS.get(head[pe + 4:pe + 6])
    if not bits:
        sys.exit(f"{exe.name} isn't a 32- or 64-bit x86 program")
    return bits


def windows_path(path):
    # The folder as the game sees it. Wine maps the Linux root directory to Z:.
    if os.name == "nt":
        return str(path)
    return "Z:" + str(path).replace("/", "\\")


def install(src, game_dir, name):
    # Overwrite an existing file in whatever case it's spelled, so a Linux
    # folder never ends up with both DSOUND.DLL and dsound.dll.
    dest = find_file(game_dir, name) or game_dir / name
    shutil.copyfile(src, dest)
    print(f"  + {dest.name}")


def main():
    ap = argparse.ArgumentParser(
        prog="deploy_hrtf",
        description="Install DSOAL + SADIE KU100 HRTF into a DirectSound game's "
                    "folder for headphone 3D audio and EAX.",
        epilog=LINUX_NOTE.format(folder="/path/to/game", exe="game.exe"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("game_dir", type=Path, help="folder that contains the game's .exe")
    ap.add_argument("--exe-hint", help="part of the .exe name, if the folder has several")
    if len(sys.argv) == 1:
        ap.print_help()
        if os.name == "nt":
            input("\nPress Enter to close.")  # keeps a double-clicked window open
        return
    args = ap.parse_args()

    game_dir = args.game_dir.expanduser().resolve()
    if not game_dir.is_dir():
        sys.exit(f"{game_dir} is not a folder")
    exe = find_exe(game_dir, args.exe_hint)
    bits = exe_bits(exe)
    arch = "Win32" if bits == 32 else "Win64"
    print(f"Game: {exe.name} ({bits}-bit)")

    with tempfile.TemporaryDirectory(prefix="hrtf_deploy_") as tmp:
        tmp = Path(tmp)

        print("\n[1/3] Downloading SADIE HRTF")
        download(SADIE_URL, tmp / "sadie.zip")
        unzip(tmp / "sadie.zip", tmp / "sadie")
        mhr = next((p for p in (tmp / "sadie").rglob("*") if p.name.lower() == HRTF_FILE), None)
        if not mhr:
            sys.exit(f"{HRTF_FILE} not found in the SADIE download")

        tag, url = latest_dsoal()
        print(f"\n[2/3] Downloading DSOAL ({tag})")
        download(url, tmp / "dsoal.zip")
        unzip(tmp / "dsoal.zip", tmp / "dsoal")
        dsoal = find_dsoal(tmp / "dsoal", arch)

        ini = tmp / "alsoft.ini"
        ini.write_text(ALSOFT_INI.format(hrtf_name=HRTF_NAME, hrtf_dir=windows_path(game_dir)),
                       encoding="utf-8")

        print(f"\n[3/3] Installing into {game_dir}")
        # A dsound.dll without dsoal-aldrv.dll next to it isn't DSOAL (often
        # it's a mod loader), so keep it instead of overwriting it.
        old = find_file(game_dir, "dsound.dll")
        if old and not find_file(game_dir, "dsoal-aldrv.dll"):
            old.replace(old.with_name(old.name + ".bak"))
            print(f"  ~ kept the game's own {old.name} as {old.name}.bak")
        install(dsoal / "dsound.dll", game_dir, "dsound.dll")
        install(dsoal / "dsoal-aldrv.dll", game_dir, "dsoal-aldrv.dll")
        install(mhr, game_dir, HRTF_FILE)
        install(ini, game_dir, "alsoft.ini")

    print("\nDone. Launch the game. If audio is silent or wrong, check that the in-game")
    print("audio setting is on Surround (or whatever maps to DirectSound).")
    if os.name != "nt":
        print()
        print(LINUX_NOTE.format(folder=game_dir, exe=exe.name))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
