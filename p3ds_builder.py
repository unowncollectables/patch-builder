#!/usr/bin/env python3
"""Pokemon 3DS Builder - a one-button window around the per-game build scripts (Platinum, SoulSilver, HeartGold, Pinball, Black 2, White 2).

Tick the game(s) you want, pick the game file(s) you own and your SD card, press "Build and install". The window
downloads the project(s) if needed, works out which steps are still needed, builds the
game(s) and copies them to the card (optionally also a HOME Menu .cia). Everything else lives under "Advanced".

On Windows it runs the build inside WSL2 (wsl.exe); on Linux it runs bash directly.
Package as an .exe with build_exe.bat (PyInstaller). Standard library only.
"""
import base64, hashlib, json, os, re, string, subprocess, sys, threading, queue, time, urllib.request, webbrowser

VERSION = "1.6.3"   # bump before tagging a release; compared with the newest GitHub release
RELEASES_API = "https://api.github.com/repos/unowncollectables/patch-builder/releases/latest"
RELEASES_PAGE = "https://github.com/unowncollectables/patch-builder/releases/latest"

IS_WIN = os.name == "nt"
HERE = os.path.dirname(os.path.abspath(sys.argv[0] if getattr(sys, "frozen", False) else __file__))
# The .exe carries its own copy of the build scripts (build_exe.bat bundles them), so it works from any folder.
SCRIPTS = getattr(sys, "_MEIPASS", HERE)
SETTINGS = os.path.join(os.path.expanduser("~"), ".p3ds_builder.json")
FIELDS = ["repo", "ssrepo", "hgrepo", "pbrepo", "b2w2repo", "platinum", "soulsilver", "heartgold", "pinball", "black2", "white2", "fanpack", "out", "sd"]
DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Documents", "Pokemon 3DS Builds")
LAST_LOG = os.path.join(DEFAULT_OUT, "p3ds_builder_last_log.txt")   # easy to find in Documents (was your user folder)
PLAT_SHA1 = "0862ec35b24de5c7e2dcb88c9eea0873110d755c"
SS_SHA1 = "f8dc38ea20c17541a43b58c5e6d18c1732c7e582"   # pspoke's tested SoulSilver (US) dump; upstream.lock in the SoulSilver repo
GAMES = {   # per game: the build script, the config field holding its project folder, a file that marks that folder
    "platinum":   {"script": "p3ds_build.sh", "repo": "repo",   "marker": "work_patches",   "name": "Platinum",
                   "folders": ["3ds-platinum", "platinum3ds"]},
    "soulsilver": {"script": "ss_build.sh",   "repo": "ssrepo", "marker": "upstream.lock",  "name": "SoulSilver",
                   "folders": ["Pokemon-Soulsilver-New3ds", "pokemon-soulsilver-new3ds"]},
    # HeartGold (experimental) is the SoulSilver port built as a separate game. Same GitHub project, but its own clone
    # (p3ds_get.sh heartgold), its own build tree, SD folder, save and .cia: nothing of SoulSilver's is read or written.
    "heartgold":  {"script": "hg_build.sh",   "repo": "hgrepo", "marker": "heartgold3ds",   "name": "HeartGold",
                   "folders": ["Pokemon-HeartGold-New3ds", "pokemon-heartgold-new3ds"]},
    # Pokemon Pinball: Ruby & Sapphire is a GBA game (.gba). Its project rebuilds the game from the pret decompilation,
    # checks that against the user's ROM, and compiles the whole game into the .3dsx: no ROM goes on the SD card.
    "pinball":    {"script": "pinball_build.sh", "repo": "pbrepo", "marker": "game.mk",     "name": "Pinball",
                   "folders": ["Pokemon-Pinball-New3ds", "pokemon-pinball-new3ds"]},
    # Black 2 and White 2 are two outputs of the same New 3DS port (one clone, two ROMs, two SD folders).
    "black2":     {"script": "b2w2_build.sh", "repo": "b2w2repo", "marker": "n3ds",         "name": "Black 2",
                   "folders": ["Pokemon-Black2-White2-New3ds", "pokemon-black2-white2-new3ds"]},
    "white2":     {"script": "b2w2_build.sh", "repo": "b2w2repo", "marker": "n3ds",         "name": "White 2",
                   "folders": ["Pokemon-Black2-White2-New3ds", "pokemon-black2-white2-new3ds"]},
}
PINBALL_SHA1 = "9fec81ce2c5df589e0371a0bf2f92a5fe8db730b"   # Pokemon Pinball: Ruby & Sapphire (US); rom_sha1 in its upstream.lock
B2_SHA1 = "e51e6dfb8678a3d19dcd2a10691b96a569ca0abb"   # Black 2 US; black2_us_sha1 in the B2W2 repo's upstream.lock
W2_SHA1 = "b5d7490be7b415b8f1e672a53e978a9cc667e56a"   # White 2 US; white2_us_sha1 there
ROM_EXT = {"pinball": ".gba"}   # every other game is a DS game (.nds)
GAME_FILETYPES = [("Game files", "*.nds *.gba"), ("DS game files", "*.nds"), ("GBA game files", "*.gba")]
HG_SHA1 = "4fcded0e2713dc03929845de631d0932ea2b5a37"   # HeartGold (US); heartgold_sha1 in the SoulSilver repo's upstream.lock
HG_FILES_SHA1 = "8b84c6b2d8f980f8c6247cc6814e7557f927dced"   # heartgold_files_sha1 there: every data file and overlay of that dump
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WIN else 0
FRIENDLY = {"check": "Checking setup", "needs": "Working out what is needed", "setup": "Installing build tools (one time)",
            "link": "Linking project folder", "stage": "Checking your game file", "pspoke": "Preparing pspoke",
            "full": "Building the whole game (first time, long)", "patches": "Installing your patches",
            "testpatches": "Testing your patches", "relink": "Compiling and linking",
            "followers": "Making following-Pokemon data", "deploy": "Copying to the SD card",
            "get": "Downloading the project", "build": "Compiling the game (first time, long)",
            "b2sprites": "Making the Black 2 sprites (first time about 5 minutes)", "cia": "Making the HOME Menu installer (.cia)"}

# Rough weight and expected seconds of each step: the progress bar fills by weight and creeps inside a long step,
# so a first-time install visibly moves instead of sitting at 0% for half an hour.
STEP_WEIGHT = {"setup": 6, "link": 1, "stage": 1, "pspoke": 4, "full": 20, "build": 20, "patches": 3, "testpatches": 3,
               "relink": 4, "followers": 2, "deploy": 1, "cia": 3, "check": 1, "b2sprites": 4}
STEP_SECS = {"setup": 600, "pspoke": 300, "full": 1500, "build": 1500, "relink": 240, "patches": 90, "cia": 180, "b2sprites": 300}
NEED_TEXT = {"setup": "the build tools (Linux packages and devkitPro)", "link": "the project folder link",
             "pspoke": "the Platinum game base (pspoke)", "full": "the first full build of the game"}

# Advanced buttons: name -> [(needs root, steps)]. "auto" (the big button) is planned at run time.
PIPELINES = {
    "check":   [(False, ["check"])],
    "install": [(True, ["setup", "link"])],
    "test":    [(False, ["testpatches"])],
    "quick":   [(False, ["patches", "relink", "deploy"])],
    "full":    [(False, ["check", "stage", "pspoke"]), (True, ["link"]),
                (False, ["full", "patches", "relink", "followers", "deploy"])],
    "cleantree": [(False, ["cleantree"])],
}
PINBALL_PIPELINES = {   # Pinball has no separate link step: its build step ends with the .3dsx
    "check":   [(False, ["check"])],
    "install": [(True, ["setup"])],
    "quick":   [(False, ["build", "deploy"])],
    "full":    [(False, ["check", "stage", "build", "deploy"])],
    "cleantree": [(False, ["cleantree"])],
}
SS_PIPELINES = {   # the same Advanced buttons for SoulSilver
    "check":   [(False, ["check"])],
    "install": [(True, ["setup"])],
    "quick":   [(False, ["link", "deploy"])],
    "full":    [(False, ["check", "stage", "build", "link", "deploy"])],
    "cleantree": [(False, ["cleantree"])],
}

# Known failure text -> what to tell the user. First match wins; the script's own ##HINT lines win over these.


WRAP = 480      # text width (pixels) of the window's labels

HINTS = [
    (r"0x80370102|Virtual Machine Platform|virtualization|HCS_E_HYPERV_NOT_INSTALLED",
     "Windows cannot start Linux because virtualization is off. Turn on 'Virtualization' (Intel VT-x / AMD SVM) in your PC's BIOS/UEFI settings, then press the button again."),
    (r"Black 2 / White 2 project is private|Pokemon-Black2-White2-New3ds",
     "This Black 2 / White 2 project is private. In WSL, sign into GitHub with:  gh auth login   then press the button again. Or in Advanced, pick a folder you already cloned."),
    (r"Platinum project is not public|could not read Username|Repository not found|Authentication failed",
     "The Platinum project is not public yet, so the builder cannot download it. Nothing is wrong with your computer or game file. Wait for the public release, then press the button again."),
    (r"Cannot (?:open|mkdir)[^\n]*Function not implemented",
     "Your Ubuntu is running as old WSL 1, which cannot unpack the 3DS tools. Open PowerShell and run:  wsl --update   then  wsl --set-version Ubuntu 2   (if Windows is out of date, run Windows Update first), then press the button again."),
    (r"No space left on device","The disk is full. Free up about 10 GB and press the button again."),
    (r"Could not resolve host|Temporary failure in name resolution|unable to access 'https|Failed to fetch",
     "Could not download something. Check that this computer is online, then press the button again."),
    (r"Read-only file system", "The SD card is write-protected. Slide its lock switch up, plug it back in, try again."),
    (r"\$'\\r': command not found", "A script has Windows line endings. Press the button again (they are fixed automatically)."),
    (r"has no installed distributions|There is no distribution",
     "WSL has no Linux installed yet. Open PowerShell and run:  wsl --install -d Ubuntu   then restart."),
    (r"Permission denied.*(?:\.p3ds|sdmc|/mnt/)|Operation not permitted",
     "Windows or the SD card refused to let the builder write there. Close anything that has the folder open (File Explorer, FBI), check the SD card lock switch, and press the button again."),
    (r"git: command not found|git is not installed",
     "Git is missing. Press Build again: the builder installs it for you (it may ask for admin rights)."),
    (r"No module named '?ndspy",
     "A Python helper (ndspy) is missing. Press Build again: the builder installs it for you."),
    (r"devkitPro.*(?:404|not found)|dkp-pacman.*(?:error|failed)",
     "The 3DS compiler download failed. Check that this computer is online and press the button again."),
    (r"sudo: a password is required", "Installing tools needs admin rights. On Linux run:  sudo bash p3ds_build.sh setup"),
]


MEMORY_RE = re.compile(r"virtual memory exhausted|cc1.*: out of memory|Killed\s+signal|"
                       r"internal compiler error: Killed", re.I)


# Build errors that can be caused by cached objects or generated files.
STALE_RE = re.compile(r"still holds a raw|undefined reference|No rule to make target|"
                      r"file format not recognized|multiple definition", re.I)


def sq(s):
    return "'" + str(s).replace("'", "'\\''") + "'"


def wsl_unc_to_linux(p):
    r"""\\wsl$\Ubuntu\home\me\x or \\wsl.localhost\Ubuntu\home\me\x -> /home/me/x (else None)."""
    m = re.match(r"^\\\\(?:wsl\$|wsl\.localhost)\\[^\\]+(\\.*)?$", p, re.I)
    if m:
        return (m.group(1) or "\\").replace("\\", "/")
    return None


def drive_to_mnt(p):
    """'F:\\', 'F:', 'f:/', 'F:\\a\\b' -> '/mnt/f/', '/mnt/f/', '/mnt/f/', '/mnt/f/a/b' (else None)."""
    m = re.match(r"^([A-Za-z]):([\\/].*)?$", (p or "").strip().strip('"').strip())
    if not m:
        return None
    rest = (m.group(2) or "/").replace("\\", "/")
    return "/mnt/" + m.group(1).lower() + re.sub(r"/+", "/", rest)


def path_expr(p):
    """Shell expression giving the Linux path for a user-entered path (Windows paths via wslpath)."""
    if not p:
        return "''"
    if IS_WIN:
        lin = wsl_unc_to_linux(p)
        if lin is not None:
            return sq(lin)
        lin = drive_to_mnt(p)
        if lin is not None:      # X:\... -> /mnt/x/... directly; wslpath fails (prints nothing) for a drive WSL has not mounted
            return sq(lin)
        if len(p) > 1 and p[1] == ":" or p.startswith("\\\\"):
            return '"$(wslpath -a -u %s)"' % sq(p.replace("\\", "/") if len(p) > 1 and p[1] == ":" else p)
    return sq(p)


def build_command(cfg, root, steps, legacy=False, game="platinum"):
    """argv that runs `steps` of the game's build script; `root` runs it as root (WSL: -u root)."""
    exports = ["export P3DS_ROOT=" + path_expr(cfg[GAMES[game]["repo"]])]
    if cfg.get("cia"):
        exports.append("export P3DS_CIA=1")
    if cfg.get("low_memory"):
        exports.append("export P3DS_JOBS=1 MAKEFLAGS=-j1")
    if cfg.get("sd") and not IS_WIN:      # on Windows the exe itself copies to the card (sd_copy), WSL never sees it
        exports.append("export P3DS_SD_WANTED=1")
    if cfg.get("want_b2spr"):
        exports.append("export P3DS_B2SPRITES=1")
    if game == "black2":
        exports.append("export P3DS_B2W2_GAME=b2")
    elif game == "white2":
        exports.append("export P3DS_B2W2_GAME=w2")
    for key, var in (("platinum", "P3DS_PLATINUM"), ("soulsilver", "P3DS_SOULSILVER"), ("heartgold", "P3DS_HEARTGOLD"), ("pinball", "P3DS_PINBALL"), ("black2", "P3DS_BLACK2"), ("white2", "P3DS_WHITE2"), ("fanpack", "P3DS_FAN_PACK"), ("sd", "P3DS_SD"), ("out", "P3DS_OUT")):
        if key == "sd" and IS_WIN:
            continue
        if cfg.get(key):
            exports.append("export %s=%s" % (var, path_expr(cfg[key])))
    if legacy:
        exports.append("export P3DS_LEGACY=1")
    # setsid: the build gets its own process group, so Cancel can stop make/gcc too, not just bash.
    script = "; ".join(exports) + "; exec setsid -w bash " + path_expr(os.path.join(SCRIPTS, GAMES[game]["script"])) + " " + " ".join(steps)
    return wrap_script(script, root)


def get_command(cfg, game, what=None, root=False):
    """argv that downloads/updates a project folder (p3ds_get.sh); what='ensure-git' installs git as root."""
    exports = ["export P3DS_OFFLINE=1"] if cfg.get("offline") else []
    if cfg.get(GAMES[game]["repo"]):
        exports.append("export P3DS_DEST=" + path_expr(cfg[GAMES[game]["repo"]]))
    script = "; ".join(exports + ["exec bash " + path_expr(os.path.join(SCRIPTS, "p3ds_get.sh")) + " " + (what or game)])
    return wrap_script(script, root)


def wrap_script(script, root):
    if IS_WIN:
        return ["wsl.exe"] + (["-u", "root"] if root else []) + ["--", "bash", "-c", script]
    if not root or os.geteuid() == 0:
        return ["bash", "-c", script]
    return ["pkexec", "bash", "-c", script] if not sudo_ok() and which("pkexec") else ["sudo", "-n", "bash", "-c", script]


def game_out_dir(repo, game):
    """Folder holding the built game. A Linux/WSL path is joined with '/', a Windows path with '\\'."""
    sub = [SD_LAYOUT[game][0], "full"]
    if repo.startswith("/"):
        return "/".join([repo.rstrip("/")] + sub)
    return "\\".join([repo.rstrip("/\\")] + sub)


SD_LAYOUT = {   # game -> (sd folder, .3dsx name, .cia name on the card, nds name, save name)
    "platinum":   ("platinum3ds", "platinum3ds_full.3dsx", "platinum3ds.cia", "platinum.nds", "platinum.sav"),
    "soulsilver": ("soulsilver3ds", "soulsilver3ds.3dsx", "soulsilver3ds.cia", "soulsilver.nds", "soulsilver.sav"),
    "heartgold":  ("heartgold3ds", "heartgold3ds.3dsx", "heartgold3ds.cia", "heartgold.nds", "heartgold.sav"),
    "pinball":    ("pinball-rs", "pinball-rs.3dsx", "pinball-rs.cia", None, "pinball.sav"),   # None: no ROM on the card
    "black2":     ("black2_3ds", "black2_3ds.3dsx", "black2_3ds.cia", None, "black2.sav"),    # data is nitrofs/overlays, not a raw .nds
    "white2":     ("white2_3ds", "white2_3ds.3dsx", "white2_3ds.cia", None, "white2.sav"),
}


def _nds_files_sha1(path):
    """One SHA1 over the SHA1 of every file in a .nds file table (game data and overlays; not the boot code).
    Same value as scripts/hg_romcheck.py in the SoulSilver repo. None if the file is not a readable .nds."""
    import struct
    with open(path, "rb") as f:
        d = f.read()
    if len(d) < 0x200:
        return None
    fat, size = struct.unpack_from("<II", d, 0x48)
    if fat + size > len(d) or size % 8:
        return None
    h = hashlib.sha1()
    for i in range(size // 8):
        a, e = struct.unpack_from("<II", d, fat + i * 8)
        if not (0 <= a <= e <= len(d)):
            return None
        h.update(hashlib.sha1(d[a:e]).digest())
    return h.hexdigest()


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _copy_to_card(src, dest, *, verify=False):
    """Publish a complete file on the card, leaving the old file if copying fails."""
    import shutil
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=".p3ds-", suffix=".tmp", dir=os.path.dirname(dest))
    os.close(fd)
    try:
        shutil.copyfile(src, tmp)
        if verify and _sha1(src) != _sha1(tmp):
            raise OSError("the copy did not match the original")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def sd_copy(game, out_dir, sd, rom, log=print, *, include_cia=True):
    """Copy a finished game from the Windows output folder to the SD card, from Windows (no WSL involved).
    Backs up the save first, keeps one .prev of the old .3dsx, copies the user's .nds only if the card has none.
    Never deletes or overwrites a save. Returns (ok, message, sd game folder)."""
    import time
    folder, dotx, cia, nds, sav = SD_LAYOUT[game]
    name = GAMES[game]["name"]
    src = os.path.join(out_dir, name)
    if not os.path.isfile(os.path.join(src, dotx)):
        return False, "The finished %s game was not found in your output folder (%s). Press the button again." % (name, src), ""
    if not os.path.isdir(sd):
        return False, "The SD card (%s) is not there any more. Plug it in and press the button again." % sd, ""
    d = os.path.join(sd, "3ds", folder)
    try:
        os.makedirs(d, exist_ok=True)
        if os.path.isfile(os.path.join(d, sav)):
            os.makedirs(os.path.join(d, "save_backups"), exist_ok=True)
            bk = os.path.join(d, "save_backups", "%s_%s_%09d.sav" %
                              (sav[:-4], time.strftime("%Y%m%d_%H%M%S"), time.time_ns() % 1_000_000_000))
            _copy_to_card(os.path.join(d, sav), bk)
            log("  [ok]      save backed up to %s\n" % bk)
        if os.path.isfile(os.path.join(d, dotx)):
            _copy_to_card(os.path.join(d, dotx), os.path.join(d, dotx + ".prev"))
        _copy_to_card(os.path.join(src, dotx), os.path.join(d, dotx), verify=True)
        log("  [ok]      %s copied to %s\n" % (dotx, d))
        if nds and rom and os.path.isfile(rom) and not os.path.isfile(os.path.join(d, nds)):
            _copy_to_card(rom, os.path.join(d, nds))
            log("  [ok]      your game file copied as %s\n" % nds)
        b2 = os.path.join(src, "b2sprites.bin")   # Black 2 battle sprites, made from the user's Black 2 / White 2 ROM
        if game in ("soulsilver", "heartgold") and os.path.isfile(b2):
            _copy_to_card(b2, os.path.join(d, "b2sprites.bin"))
            log("  [ok]      Black 2 battle sprites copied (L+R+Y > BATTLE > Black 2 sprites)\n")
        fb = os.path.join(src, "followers.bin")
        if game == "platinum" and os.path.isfile(fb):
            _copy_to_card(fb, os.path.join(d, "followers.bin"))
        if game in ("black2", "white2"):
            import shutil
            for name in ("nitrofs", "overlays"):
                s = os.path.join(src, name)
                if os.path.isdir(s):
                    shutil.copytree(s, os.path.join(d, name), dirs_exist_ok=True)
                    log("  [ok]      %s copied to %s\n" % (name, d))
            hdr = os.path.join(src, "rom_header.bin")
            if os.path.isfile(hdr):
                _copy_to_card(hdr, os.path.join(d, "rom_header.bin"))
            for extra in ("followers_fan.bin", "FOLLOWER_CREDITS.txt"):
                p = os.path.join(src, extra)
                if os.path.isfile(p):
                    _copy_to_card(p, os.path.join(d, extra))
                    log("  [ok]      %s copied to %s\n" % (extra, d))
        if include_cia and os.path.isfile(os.path.join(src, cia)):
            os.makedirs(os.path.join(sd, "cias"), exist_ok=True)
            _copy_to_card(os.path.join(src, cia), os.path.join(sd, "cias", cia))
            log("  [ok]      HOME Menu installer copied to %s (install it with FBI)\n" % os.path.join(sd, "cias", cia))
    except PermissionError:
        return False, "The SD card is write-protected or in use. Slide its lock switch up, plug it back in, and try again.", d
    except OSError as e:
        if getattr(e, "errno", 0) == 28:
            return False, "The SD card is full. Free up about 200 MB on it and press the button again.", d
        return False, "Copying to the SD card failed (%s). Re-seat the card and try again." % (e.strerror or e), d
    return True, "", d



def sd_copy_b2sprites(out_dir, sd, log):
    """Sprites-only run on Windows: copy b2sprites.bin into the SoulSilver folder (and HeartGold's, if it is there)."""
    src = os.path.join(out_dir, "SoulSilver", "b2sprites.bin")
    if not os.path.isfile(src):
        return False, "The Black 2 sprites were not found in your output folder (%s). Press the button again." % src, ""
    if not os.path.isdir(sd):
        return False, "The SD card (%s) is not there any more. Plug it in and press the button again." % sd, ""
    done = ""
    try:
        for folder in ("soulsilver3ds", "heartgold3ds"):
            d = os.path.join(sd, "3ds", folder)
            if folder == "heartgold3ds" and not os.path.isdir(d):
                continue
            os.makedirs(d, exist_ok=True)
            _copy_to_card(src, os.path.join(d, "b2sprites.bin"), verify=True)
            log("  [ok]      Black 2 sprites copied to %s\n" % d)
            done = done or d
    except PermissionError:
        return False, "The SD card is write-protected or in use. Slide its lock switch up, plug it back in, and try again.", ""
    except OSError as e:
        return False, "Copying to the SD card failed (%s). Re-seat the card and try again." % (e.strerror or e), ""
    log("  Turn them on in the game: L+R+Y > BATTLE > Black 2 sprites.\n")
    return True, "", done

def update_asset(release):
    """Return the published Windows asset and its SHA-256 for this repository."""
    tag = release.get("tag_name", "")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        return None
    url = RELEASES_PAGE.removesuffix("/latest") + "/download/" + tag + "/Pokemon3DSBuilder.exe"
    for asset in release.get("assets", []):
        digest, size = asset.get("digest") or "", asset.get("size")
        if (asset.get("browser_download_url") == url and asset.get("state") == "uploaded"
                and re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
                and type(size) is int and 0 < size <= 100 * 1024 * 1024):
            return url, digest[7:], size
    return None


def newer_release():
    """Return the latest stable release metadata if it is newer than this builder."""
    try:
        with urllib.request.urlopen(urllib.request.Request(RELEASES_API, headers={"User-Agent": "p3ds-builder"}), timeout=8) as r:
            release = json.load(r)
        tag = release.get("tag_name", "")
        if not release.get("draft") and not release.get("prerelease") and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
            version = tuple(map(int, tag[1:].split(".")))
            if version > tuple(map(int, VERSION.split("."))):
                return release
    except (OSError, ValueError):
        pass
    return None


def stage_update(asset, executable):
    """Download beside the executable so Windows can replace it on the same volume."""
    import tempfile
    from pathlib import Path

    url, expected_digest, expected_size = asset
    deadline = time.monotonic() + 120
    digest = hashlib.sha256()
    size = 0
    output = tempfile.NamedTemporaryFile(prefix=".p3ds-update-", suffix=".exe", delete=False,
                                         dir=Path(executable).parent)
    staged = Path(output.name)
    try:
        with output:
            req = urllib.request.Request(url, headers={"User-Agent": "p3ds-builder"})
            with urllib.request.urlopen(req, timeout=15) as response:
                for chunk in iter(lambda: response.read(128 * 1024), b""):
                    size += len(chunk)
                    if size > expected_size or time.monotonic() > deadline:
                        raise OSError("The update download exceeded its expected size or time limit.")
                    digest.update(chunk)
                    output.write(chunk)
            if size != expected_size or digest.hexdigest() != expected_digest:
                raise OSError("The downloaded update did not match GitHub's checksum.")
    except BaseException:
        staged.unlink(missing_ok=True)
        raise
    return staged


# The helper waits for the app and its PyInstaller bootloader to release the file.
# Windows paths are passed as environment variables so they are never parsed as PowerShell code.
UPDATE_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$target = $env:P3DS_UPDATE_TARGET
$staged = $env:P3DS_UPDATE_STAGED
$backup = "$staged.previous.exe"
$exited = $false
$replaced = $false
try {
    $parent = Get-Process -Id ([int]$env:P3DS_UPDATE_PID) -ErrorAction SilentlyContinue
    if ($parent -and !$parent.WaitForExit(30000)) {
        throw 'The builder did not close in time.'
    }
    $exited = $true
    for ($attempt = 0; ; $attempt++) {
        try {
            [IO.File]::Replace($staged, $target, $backup)
            $replaced = $true
            break
        } catch [IO.IOException] {
            if ($attempt -ge 39) { throw }
            Start-Sleep -Milliseconds 250
        }
    }
    Start-Process -FilePath $target -WorkingDirectory ([IO.Path]::GetDirectoryName($target))
    Remove-Item -LiteralPath $backup -ErrorAction SilentlyContinue
} catch {
    $reason = $_.Exception.Message
    $restart = $target
    if ($replaced) {
        try { [IO.File]::Replace($backup, $target, $staged) }
        catch { $restart = $backup }
    }
    if ($exited) {
        Start-Process -FilePath $restart -ErrorAction SilentlyContinue
    }
    Add-Type -AssemblyName PresentationFramework
    [void][System.Windows.MessageBox]::Show(
        "The builder could not install the update. $reason", 'Pokemon 3DS Builder')
} finally {
    Remove-Item -LiteralPath $staged -ErrorAction SilentlyContinue
}
"""


def launch_update(staged, executable):
    import base64

    env = dict(os.environ, P3DS_UPDATE_STAGED=os.fspath(staged), P3DS_UPDATE_TARGET=os.fspath(executable),
               P3DS_UPDATE_PID=str(os.getpid()), PYINSTALLER_RESET_ENVIRONMENT="1")
    encoded = base64.b64encode(UPDATE_SCRIPT.encode("utf-16-le")).decode("ascii")
    powershell = os.path.join(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    subprocess.Popen([powershell, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                     env=env, creationflags=NO_WINDOW)


def cancel_command():
    kill = 'for f in /tmp/p3ds_builder.*.pid; do [ -f "$f" ] && kill -TERM -- -"$(cat "$f")" 2>/dev/null; rm -f "$f"; done; true'
    if IS_WIN:
        return ["wsl.exe", "-u", "root", "--", "bash", "-c", kill]
    return ["bash", "-c", kill]


def which(x):
    from shutil import which as w
    return w(x)


def sudo_ok():
    try:
        return subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=5).returncode == 0
    except Exception:
        return False


def install_wsl():
    """Windows: one elevated PowerShell (one UAC prompt) runs 'wsl --update' (failure ignored), then
    'wsl --install -d Ubuntu-24.04', falling back to 'wsl --install -d Ubuntu' when an older WSL does not know the
    24.04 name ("Invalid distribution name", issue #82). Nothing is left to run at boot.
    Ubuntu 24.04 preferred because the animated 3D HOME Menu banner needs Python 3.12. Returns (ok, error text)."""
    try:
        # -Wait -PassThru: only report success if the elevated installer really ran and finished (a declined
        # permission box or a failed install gives a non-zero code); the installer gets its own visible console window.
        inner = ("wsl --update; wsl --install -d Ubuntu-24.04; "
                 "if ($LASTEXITCODE -ne 0) { wsl --install -d Ubuntu }; exit $LASTEXITCODE")
        enc = base64.b64encode(inner.encode("utf-16-le")).decode("ascii")
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "try { $p = Start-Process powershell -ArgumentList '-NoProfile','-EncodedCommand','%s' -Verb RunAs " % enc +
                            "-WindowStyle Normal -Wait -PassThru; exit $p.ExitCode } catch { Write-Output $_.Exception.Message; exit 99 }"],
                           capture_output=True, creationflags=NO_WINDOW, timeout=3600)
        if r.returncode != 0:
            msg = (r.stdout + r.stderr).replace(b"\x00", b"").decode("utf-8", "replace").strip()
            return False, ("the permission box was declined or the install failed (code %d). %s" % (r.returncode, msg[:200])).strip()
    except Exception as e:
        return False, str(e)
    return True, ""


def clean_boot_entries():
    """Windows: remove anything this builder (any version) could have left to start at boot: Run/RunOnce values,
    scheduled tasks and Startup-folder shortcuts. Returns a list of what was removed (empty = nothing found)."""
    removed = []
    if not IS_WIN:
        return removed
    for hive in (r"HKCU\Software\Microsoft\Windows\CurrentVersion\RunOnce", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run"):
        for name in ("Pokemon3DSBuilder", "Pokemon 3DS Builder", "P3DSBuilder"):
            try:
                r = subprocess.run(["reg", "delete", hive, "/v", name, "/f"], capture_output=True, creationflags=NO_WINDOW, timeout=30)
                if r.returncode == 0:
                    removed.append("startup entry %s\\%s" % (hive.split("\\")[-1], name))
            except Exception:
                pass
    for name in ("Pokemon3DSBuilder", "Pokemon 3DS Builder", "P3DSBuilder"):
        try:
            r = subprocess.run(["schtasks", "/delete", "/tn", name, "/f"], capture_output=True, creationflags=NO_WINDOW, timeout=30)
            if r.returncode == 0:
                removed.append("scheduled task " + name)
        except Exception:
            pass
    try:
        folder = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
        for n in os.listdir(folder):
            if "pokemon" in n.lower() and "builder" in n.lower():
                os.remove(os.path.join(folder, n))
                removed.append("Startup shortcut " + n)
    except Exception:
        pass
    return removed


def wsl_set_done():
    """WSL works: remember it so the installer is never offered again."""
    try:
        with open(SETTINGS + ".wsl", "w") as f:
            f.write("done")
    except Exception:
        pass


VIRT_RE = r"virtualization|virtual machine platform|0x80370102|0x80370114|hcs_e_|hyper-v|hypervisor"


def wsl_probe_text():
    """What 'wsl --status' says, cleaned up (shown to the user when WSL will not start)."""
    try:
        r = subprocess.run(["wsl.exe", "--status"], capture_output=True, timeout=60, creationflags=NO_WINDOW)
        return (r.stdout + r.stderr).replace(b"\x00", b"").decode("utf-8", "replace").strip()
    except Exception as e:
        return str(e)


def _wsl_state_file():
    """(attempts, time of the last attempt) from the small file beside the settings; attempts is 99 once WSL worked."""
    try:
        with open(SETTINGS + ".wsl") as f:
            t = f.read().strip()
        if t == "done":
            return 99, 0.0
        n, _, when = t.partition(",")
        return int(n or 0), float(when or 0)
    except Exception:
        return 0, 0.0


def wsl_tries():
    """How many times this builder already ran the WSL installer (99 = WSL has worked here)."""
    return _wsl_state_file()[0]


def wsl_tried():
    import time
    try:
        with open(SETTINGS + ".wsl", "w") as f:
            f.write("%d,%f" % (wsl_tries() + 1, time.time()))
    except Exception:
        pass


def restarted_since_install():
    """True if Windows has been restarted since the last WSL installer run (the first run only turns the features on;
    Ubuntu itself is downloaded by a second run after that restart)."""
    import time
    when = _wsl_state_file()[1]
    if not when:
        return True
    try:
        import ctypes
        up = ctypes.windll.kernel32.GetTickCount64() / 1000.0
    except Exception:
        return True
    return time.time() - up > when + 5


def enable_wsl_requirements():
    """Windows: turn on the Windows features WSL2 needs and the hypervisor, elevated (UAC). Returns (ok, error text).
    Reversible: dism /disable-feature, bcdedit /set hypervisorlaunchtype off."""
    cmd = ("dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart; $a=$LASTEXITCODE; "
           "dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart; $b=$LASTEXITCODE; "
           "bcdedit.exe /set hypervisorlaunchtype auto; $c=$LASTEXITCODE; "
           "if (($a -ne 0 -and $a -ne 3010) -or ($b -ne 0 -and $b -ne 3010) -or $c -ne 0) { exit 1 } else { exit 0 }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "try { $p = Start-Process powershell -ArgumentList '-NoProfile','-Command',\"%s\" -Verb RunAs "
                            "-WindowStyle Normal -Wait -PassThru; exit $p.ExitCode } catch { Write-Output $_.Exception.Message; exit 99 }"
                            % cmd.replace('"', '`"')],
                           capture_output=True, creationflags=NO_WINDOW, timeout=1800)
    except Exception as e:
        return False, str(e)
    if r.returncode != 0:
        return False, "the permission box was declined or a step failed (code %d)" % r.returncode
    return True, ""


def wsl_state():
    """'ok' | 'no-wsl' | 'no-distro' | 'no-virt' (always 'ok' off Windows). 'no-virt' = Windows will not start WSL2
    (Virtual Machine Platform off, hypervisor off, or BIOS virtualization off); another restart will not fix that."""
    if not IS_WIN:
        return "ok"
    try:
        r = subprocess.run(["wsl.exe", "-e", "true"], capture_output=True, timeout=60, creationflags=NO_WINDOW)
    except Exception:
        return "no-wsl"
    if r.returncode == 0:
        try:        # WSL runs, but is a real Ubuntu in it? (e.g. only Docker's hidden helper Linux counts as "working")
            lr = subprocess.run(["wsl.exe", "-l", "-q"], capture_output=True, timeout=30, creationflags=NO_WINDOW)
            names = lr.stdout.replace(b"\x00", b"").decode("utf-8", "replace").lower().split()
            if names and not any(n.startswith(("ubuntu", "debian")) for n in names):
                return "no-distro"
        except Exception:
            pass
        return "ok"
    out = (r.stdout + r.stderr).replace(b"\x00", b"").decode("utf-8", "replace").lower()
    if re.search(VIRT_RE, out):
        return "no-virt"
    if "distribution" in out:
        return "no-distro"
    return "no-virt" if re.search(VIRT_RE, wsl_probe_text().lower()) else "no-wsl"


def preflight_problems(path, offline=False):
    """Plain-English warnings found before a build starts: low disk space, no internet. Empty list = all fine."""
    out = []
    try:
        import shutil
        d = path if os.path.isdir(path) else os.path.expanduser("~")
        free = shutil.disk_usage(d).free // (1 << 30)
        if free < 10:
            out.append("Only %d GB free on the drive for the finished game. The first build needs about 10 GB free." % free)
    except Exception:
        pass
    if not offline:
        try:
            urllib.request.urlopen("https://github.com", timeout=6).close()
        except Exception:
            out.append("This computer could not reach github.com. Check your internet connection (the builder downloads the "
                       "project and the build tools).")
    return out


def pc_report(path=""):
    """Plain-English health report of this PC for the Check setup button: [(ok, text)]."""
    out = []
    if IS_WIN:
        w = wsl_state()
        out.append((w == "ok", {"ok": "WSL + Ubuntu: installed and starting.",
                                "no-wsl": "WSL: not installed yet (Build installs it).",
                                "no-distro": "WSL: installed but Ubuntu is missing (Build installs it).",
                                "no-virt": "WSL: installed but Windows cannot start it (virtualization / Virtual Machine Platform / "
                                           "hypervisor is off). Press Build for the one-click fix. Windows says: "
                                           + wsl_probe_text()[:200].replace("\n", " ")}[w]))
    probs = preflight_problems(path)
    out.append((not probs, "Disk space and internet: OK." if not probs else " ".join(probs)))
    return out


def find_nds(want):
    """Look for a matching game file in the usual places (not a full disk scan). Returns a path or ''."""
    ext = ROM_EXT.get(want, ".nds")
    home = os.path.expanduser("~")
    dirs = [os.path.join(home, d) for d in ("Downloads", "Desktop", "Documents", "Games", "Roms", "ROMs")] + [home]
    if IS_WIN:
        dirs += [os.path.join(os.environ.get("OneDrive", ""), d) for d in ("Desktop", "Documents") if os.environ.get("OneDrive")]
    seen = set()
    for d in dirs:
        for depth, base in ((0, d), (1, d)):
            try:
                subs = [base] if depth == 0 else [os.path.join(d, x) for x in os.listdir(d) if os.path.isdir(os.path.join(d, x))][:60]
            except OSError:
                continue
            for sub in subs:
                try:
                    names = os.listdir(sub)
                except OSError:
                    continue
                for n in names:
                    f = os.path.join(sub, n)
                    if n.lower().endswith(ext) and f not in seen and os.path.isfile(f):
                        seen.add(f)
                        try:
                            ok, _ = rom_report(f, want)
                        except Exception:
                            ok = False
                        if ok:
                            return f
    return ""


def identify_game_file(path):
    """Recognize the game from its DS (or GBA) header. Region and dump checks happen separately."""
    with open(path, "rb") as f:
        head = f.read(0xC0)
    if len(head) == 0xC0 and head[0xB2] == 0x96 and head[0xAC:0xAF] == b"BPP":   # GBA header: fixed byte, game code
        return "pinball"
    code = head[12:16]
    if len(code) == 4:
        return {b"CPU": "platinum", b"IPG": "soulsilver", b"IPK": "heartgold", b"IRE": "black2", b"IRD": "white2"}.get(code[:3])
    return None


def rom_report(path, want="platinum", *, for_followers=False):
    """(ok, message) for a picked .nds. Mirrors rom_problem in p3ds_build.sh."""
    if not path:
        return None, ""
    if not os.path.isfile(path):
        return False, "File not found."
    try:
        with open(path, "rb") as f:
            head = f.read(0x200)
        code = head[12:16].decode("ascii", "replace") if len(head) >= 16 else ""
        rev = head[30] if len(head) > 30 else -1
        size = os.path.getsize(path)
    except OSError as e:
        return False, "Cannot read that file (%s)." % e.strerror
    if want == "pinball":
        gba = head[0xAC:0xB0].decode("ascii", "replace") if len(head) > 0xB2 and head[0xB2] == 0x96 else ""
        if not gba:
            if re.match(r"^[A-Z0-9]{4}$", code) and path.lower().endswith(".nds"):
                return False, "That is a DS game, not Pokemon Pinball: Ruby & Sapphire (a Game Boy Advance game, .gba)."
            return False, "That file is not a Game Boy Advance game (.gba)."
        if gba != "BPPE":
            if gba.startswith("BPP"):
                return False, "That is Pokemon Pinball: Ruby & Sapphire from another region (%s). It needs the US version (BPPE)." % gba
            return False, "That is not Pokemon Pinball: Ruby & Sapphire."
        if _sha1(path) != PINBALL_SHA1:
            return False, "This Pinball file does not match the clean US dump the build needs. Dump your cartridge again."
        return True, "Correct game: Pokemon Pinball: Ruby & Sapphire US."
    if want == "heartgold":
        if code == "IPGE":
            return False, "That is SoulSilver, not HeartGold. Put it in the SoulSilver box."
        if code.startswith("IRE") or code.startswith("IRD"):
            return False, "That is Pokemon Black 2 or White 2, not HeartGold. Put it in the Black 2 or White 2 box."
        if code.startswith("CPU"):
            return False, "That is Pokemon Platinum, not HeartGold. Put it in the Platinum box."
        if code != "IPKE":
            if code.startswith("IPG") or code.startswith("IPK"):
                return False, "That is HeartGold/SoulSilver from another region (%s). It needs US HeartGold (IPKE)." % code
            return False, "That is not Pokemon HeartGold."
        if _sha1(path) != HG_SHA1 and _nds_files_sha1(path) != HG_FILES_SHA1:   # boot code may differ (not used); data may not
            return False, "US HeartGold, but not the exact dump the port needs, so the build would stop. Use a clean dump of your cartridge."
        return True, "Correct game: Pokemon HeartGold US."
    if want == "soulsilver":
        if code == "IPKE":
            return False, "That is HeartGold, not SoulSilver. Put it in the HeartGold box."
        if code.startswith("IRE") or code.startswith("IRD"):
            return False, "That is Pokemon Black 2 or White 2, not SoulSilver. Put it in the Black 2 or White 2 box."
        if code.startswith("CPU"):
            return False, "That is Pokemon Platinum, not SoulSilver. Put it in the Platinum box."
        if code != "IPGE":
            if code.startswith("IPG") or code.startswith("IPK"):
                return False, "That is HeartGold/SoulSilver from another region (%s). It needs US SoulSilver (IPGE)." % code
            return False, "That is not Pokemon SoulSilver."
        if for_followers:
            return True, "US SoulSilver file for Platinum's following Pokemon."
        try:
            if _sha1(path) != SS_SHA1:
                return False, "This SoulSilver file does not match the clean US dump the build needs. Dump your cartridge again."
        except OSError as e:
            return False, "Cannot read that file (%s)." % e.strerror
        return True, "Correct game: Pokemon SoulSilver US."
    if want in ("black2", "white2"):
        other = "white2" if want == "black2" else "black2"
        other_name = "White 2" if want == "black2" else "Black 2"
        need, need_code, sha = (("Black 2", "IREO", B2_SHA1) if want == "black2" else ("White 2", "IRDO", W2_SHA1))
        if code == ("IRDO" if want == "black2" else "IREO"):
            return False, "That is %s, not %s. Put it in the %s box." % (other_name, need, other_name)
        if code.startswith("CPU"):
            return False, "That is Pokemon Platinum, not %s. Put it in the Platinum box." % need
        if code.startswith("IPG") or code.startswith("IPK"):
            return False, "That is HeartGold/SoulSilver, not %s. Put it in the SoulSilver or HeartGold box." % need
        if want == "black2" and code.startswith("IRE") and code != "IREO":
            return False, "That is Pokemon Black 2 from another region (%s). It needs the US version (IREO)." % code
        if want == "white2" and code.startswith("IRD") and code != "IRDO":
            return False, "That is Pokemon White 2 from another region (%s). It needs the US version (IRDO)." % code
        if code != need_code:
            return False, "That is not Pokemon %s (game code %s)." % (need, code)
        if _sha1(path) != sha:
            return False, "This %s file does not match the clean US dump the build needs. Dump your cartridge again." % need
        return True, "Correct game: Pokemon %s US." % need
    if not re.match(r"^[A-Z0-9]{4}$", code):
        return False, "That file is not a DS game (.nds)."
    if code.startswith("CPU") and code != "CPUE":
        return False, "That is Platinum from another region (%s). You need the US version." % code
    if code in ("IPGE", "IPKE"):
        return False, "That is HeartGold/SoulSilver, not Platinum. Put it in the SoulSilver or HeartGold box."
    if code.startswith("IRE") or code.startswith("IRD"):
        return False, "That is Pokemon Black 2 or White 2, not Platinum. Put it in the Black 2 or White 2 box."
    if code != "CPUE":
        return False, "That is not Pokemon Platinum (game code %s)." % code
    if rev == 0:
        return False, "That is US Platinum Rev 0. The build needs Rev 1 (the later printing)."
    if size < 134217728:
        return False, "That Platinum file is trimmed (%d MB). Use an untrimmed 128 MB dump." % (size // 1048576)
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != PLAT_SHA1:
        return False, "That Platinum file has been changed (patched or a bad dump). Use a clean dump of your cartridge."
    return True, "Correct game: Pokemon Platinum US Rev 1."


def find_sd_cards():
    """Folders that look like a 3DS SD card (have a 'Nintendo 3DS' folder)."""
    found = []
    if IS_WIN:
        try:
            import ctypes
            mask = ctypes.windll.kernel32.GetLogicalDrives()
            for i, letter in enumerate(string.ascii_uppercase):
                if mask & (1 << i) and letter not in "AB":
                    root = letter + ":\\"
                    if ctypes.windll.kernel32.GetDriveTypeW(root) == 2 and os.path.isdir(root + "Nintendo 3DS"):
                        found.append(root)
        except Exception:
            pass
    else:
        import glob
        for root in glob.glob("/media/*/*") + glob.glob("/run/media/*/*") + glob.glob("/mnt/*") + glob.glob("/Volumes/*"):
            if os.path.isdir(os.path.join(root, "Nintendo 3DS")):
                found.append(root)
    return found


def sd_report(path):
    if not path:
        return None, "Optional. Leave this empty to save the game to your PC."
    if not os.path.isdir(path):
        return False, "Folder not found. Is the SD card plugged in?"
    if os.path.isdir(os.path.join(path, "Nintendo 3DS")):
        return True, "Looks like a 3DS SD card. Each game gets its own folder in 3ds/ (your saves are backed up first)."
    for sub in ("3ds", "Nintendo 3DS"):
        if os.path.basename(os.path.normpath(path)).lower() == sub.lower():
            return False, "Pick the top of the SD card, not the '%s' folder inside it." % sub
    if os.path.isdir(os.path.join(path, "3ds")):
        return True, "Has a 3ds folder. Each game gets its own folder in it."
    return False, "This does not look like a 3DS SD card (no 'Nintendo 3DS' folder). Pick the top of the card."


def find_project(game="platinum"):
    """Best guess at the user's clone of a port's project (empty = the builder downloads it)."""
    g = GAMES[game]
    home = os.path.expanduser("~")
    # HeartGold always gets its own clone, found by its own folder name only: a SoulSilver folder is never reused for it.
    cands = [] if game == "heartgold" else [os.path.join(HERE, ".."), os.path.join(HERE, "..", "..")]
    for f in g["folders"]:
        cands += [os.path.join(HERE, f), os.path.join(HERE, "..", f)]
        for base in (home, os.path.join(home, "3ds"), os.path.join(home, "Documents"), os.path.join(home, "Desktop"), os.path.join(home, "Downloads")):
            cands += [os.path.join(base, f), os.path.join(base, f + "-main")]
    if game == "platinum" and not IS_WIN:
        cands.append("/workspace/platinum3ds")
    for c in cands:
        if is_project(c, game):
            return os.path.normpath(os.path.abspath(c))
    if IS_WIN:
        try:
            dirs = " ".join("~/" + f for f in g["folders"]) + (" /workspace/platinum3ds" if game == "platinum" else "")
            r = subprocess.run(["wsl.exe", "--", "bash", "-c",
                                'for d in %s; do [ -e "$d/%s" ] && { readlink -f "$d"; break; }; done' % (dirs, g["marker"])],
                               capture_output=True, timeout=30, creationflags=NO_WINDOW)
            p = r.stdout.decode("utf-8", "replace").strip()
            if p.startswith("/"):
                return p
        except Exception:
            pass
    return ""


def is_project(path, game):
    g = GAMES[game]
    if game in ("black2", "white2"):
        return (os.path.isfile(os.path.join(path, "upstream.lock")) and os.path.isfile(os.path.join(path, "n3ds", "Makefile"))
                and os.path.isfile(os.path.join(path, "scripts", "n3ds_build.sh")))
    if game == "pinball":
        return os.path.isfile(os.path.join(path, g["marker"])) and os.path.isfile(os.path.join(path, "scripts", "build.sh"))
    if not os.path.exists(os.path.join(path, g["marker"])) or not os.path.isdir(os.path.join(path, "pspoke-patches")):
        return False
    return not (game == "platinum" and os.path.isfile(os.path.join(path, "upstream.lock")))   # that one is SoulSilver


def project_report(path, game="platinum"):
    g = GAMES[game]
    if not path:
        return None, "Not downloaded yet. The builder downloads it for you when you press Build."
    if path.startswith("/") and IS_WIN:
        return True, "Inside WSL (fast builds)."
    if is_project(path, game):
        slow = IS_WIN and wsl_unc_to_linux(path) is None
        return True, "Found." + (" It is on a Windows drive, so builds are slower than inside WSL." if slow else "")
    for f in g["folders"]:
        if os.path.isdir(os.path.join(path, f)):
            return False, "Pick the %s folder inside this one." % f
    return False, "That folder is not the %s project (no %s inside). Clear the box and the builder downloads the project." % (g["name"], g["marker"])


def explain(log_text, script_hint, failed_step):
    """One plain-English sentence for the result banner."""
    if MEMORY_RE.search(log_text):
        return "The compiler may have run out of memory. Check Use less memory (slower) under Build options and retry."
    if script_hint:
        return script_hint
    for pat, msg in HINTS:
        if re.search(pat, log_text):
            return msg
    m = re.search(r"^[^\n]*\berror:[^\n]*$", log_text, re.M | re.I)
    if m:
        return ("Tool setup stopped. First error: " if failed_step == "setup" else "Build stopped. First error: ") + m.group(0).strip()[:220]
    where = FRIENDLY.get(failed_step, failed_step or "the build")
    return "Something went wrong while %s. Press 'Copy details for help' and paste it into a GitHub issue (or to an AI helper)." % where.lower()


def load_settings():
    try:
        with open(SETTINGS) as f:
            d = json.load(f)
    except Exception:
        d = {}
    out = {k: d.get(k, "") for k in FIELDS}
    out["out"] = out["out"] or DEFAULT_OUT
    out["legacy"] = bool(d.get("legacy"))
    out["cia"] = bool(d.get("cia", True))
    out["low_memory"] = bool(d.get("low_memory"))
    out["offline"] = bool(d.get("offline"))   # beginners want both the .3dsx and the HOME Menu .cia
    out["want_plat"] = bool(d.get("want_plat", out["platinum"]))
    out["want_ss"] = bool(d.get("want_ss", False))
    out["want_hg"] = bool(d.get("want_hg", False))
    out["want_pb"] = bool(d.get("want_pb", False))
    out["want_b2"] = bool(d.get("want_b2", False))
    out["want_w2"] = bool(d.get("want_w2", False))
    out["want_b2spr"] = bool(d.get("want_b2spr", False))   # Black 2 sprites for SoulSilver / HeartGold
    out["autofind"] = bool(d.get("autofind", False))
    return out


def save_settings(d):
    try:
        with open(SETTINGS, "w") as f:
            json.dump(d, f)
    except Exception:
        pass


def selected_games(c):
    return [g for g, k in (("platinum", "want_plat"), ("soulsilver", "want_ss"), ("heartgold", "want_hg"),
                           ("pinball", "want_pb"), ("black2", "want_b2"), ("white2", "want_w2")) if c.get(k)]


def sprites_only(c):
    """Only "Black 2 sprites" is ticked: make b2sprites.bin, build no game."""
    return bool(c.get("want_b2spr")) and not selected_games(c)


def b2_sprite_rom(c):
    """(file, game) the Black 2 sprites are made from: the Black 2 file, else the White 2 one."""
    if c.get("white2") and not c.get("black2"):
        return c["white2"], "white2"
    return c.get("black2", ""), "black2"


def run_games(c):
    """Games the worker runs: the ticked ones, or SoulSilver's project for a sprites-only run."""
    return selected_games(c) or (["soulsilver"] if sprites_only(c) else [])


def chosen_roms(c):
    """Files required for the selected games, plus Platinum's optional SoulSilver file and the Black 2 sprites file."""
    games = selected_games(c)
    checks = [(c[g], g, False) for g in games]
    if c.get("want_b2spr") and not ({"black2", "white2"} & set(games)):
        rom, g = b2_sprite_rom(c)
        checks.append((rom, g, False))
    if "platinum" in games and "soulsilver" not in games and c.get("soulsilver"):
        checks.append((c["soulsilver"], "soulsilver", True))
    return checks


def plan_for(game, pipe, c, needs=None):
    """[(needs_root, steps)] for one game. pipe 'auto' uses the ##NEED lines from the game's 'needs' step."""
    cia = ["cia"] if c.get("cia") else []
    if sprites_only(c) and pipe in ("auto", "full", "quick"):
        return ([(True, ["setup"])] if "setup" in (needs or []) else []) + [(False, ["b2sprites"])]
    if pipe == "auto":
        needs = needs or []
        if game == "platinum":
            plan = []
            if "setup" in needs:
                plan.append((True, ["setup"]))      # setup also makes the link
            elif "link" in needs:
                plan.append((True, ["link"]))
            rest = ["stage"] + (["pspoke"] if "pspoke" in needs else []) + (["full"] if "full" in needs else [])
            rest += ["patches", "relink"] + (["followers"] if c.get("soulsilver") else []) + cia + ["deploy"]
            return plan + [(False, rest)]
        plan = [(True, ["setup"])] if "setup" in needs else []
        if game in ("pinball", "black2", "white2"):
            return plan + [(False, ["stage", "build"] + cia + ["deploy"])]
        return plan + [(False, ["stage", "build", "link"] + cia + ["deploy"])]
    if game == "platinum":
        if pipe == "quick":
            return [(False, ["patches", "relink"] + cia + ["deploy"])]
        return PIPELINES[pipe]
    if game in ("pinball", "black2", "white2"):
        if pipe == "quick":
            return [(False, ["build"] + cia + ["deploy"])]
        return PINBALL_PIPELINES.get(pipe, [])
    if pipe == "quick":
        return [(False, ["link"] + cia + ["deploy"])]
    return SS_PIPELINES.get(pipe, [])


def run_gui():
    try:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
    except ImportError:
        print("This window needs Tk. On Ubuntu/WSL: sudo apt install python3-tk")
        sys.exit(1)

    root = tk.Tk()
    root.title("Pokemon 3DS Builder v" + VERSION)
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry("%dx%d" % (min(940, sw - 40), min(760, sh - 80)))
    root.minsize(760, 480)
    root.resizable(True, True)
    cfg = load_settings()
    for g in GAMES:
        if not cfg[GAMES[g]["repo"]]:
            cfg[GAMES[g]["repo"]] = find_project(g)
    if not cfg["sd"]:
        cards = find_sd_cards()
        if len(cards) == 1:
            cfg["sd"] = cards[0]
    vars_ = {k: tk.StringVar(value=cfg.get(k, "")) for k in FIELDS}
    legacy = tk.BooleanVar(value=cfg["legacy"])
    offline = tk.BooleanVar(value=cfg["offline"])
    want_plat = tk.BooleanVar(value=cfg["want_plat"])
    want_ss = tk.BooleanVar(value=cfg["want_ss"])
    want_hg = tk.BooleanVar(value=cfg["want_hg"])
    want_pb = tk.BooleanVar(value=cfg["want_pb"])
    want_b2 = tk.BooleanVar(value=cfg["want_b2"])
    want_w2 = tk.BooleanVar(value=cfg["want_w2"])
    want_b2spr = tk.BooleanVar(value=cfg["want_b2spr"])
    wants = (("platinum", want_plat), ("soulsilver", want_ss), ("heartgold", want_hg),
             ("pinball", want_pb), ("black2", want_b2), ("white2", want_w2))
    want_cia = tk.BooleanVar(value=cfg["cia"])
    low_memory = tk.BooleanVar(value=cfg["low_memory"])
    autofind = tk.BooleanVar(value=cfg["autofind"])
    status = tk.StringVar(value="")
    q = queue.Queue()
    st = {"proc": None, "busy": False, "cancel": False, "hint": "", "failed": "", "installed": [], "project": {},
          "planned": 0, "done_steps": 0, "cia": False,
          "plan_w": 1, "step_name": "", "done_w": 0, "cur": "", "t0": 0, "t_step": 0, "last": ""}
    activity = tk.StringVar(value="")

    # Modern flat dark theme: page background, raised cards, one accent colour.
    # Pokedex look: warm charcoal body, one solid Pokedex red, cream text. No gradients.
    BG, CARD, FG = "#161412", "#1e1b18", "#f3eee6"
    SIDE, HOVER_SIDE, TILE = "#110f0e", "#1d1a17", "#272320"   # sidebar / sidebar hover / game tiles
    PANEL, INPUT, HOVER = "#302b27", "#0f0d0c", "#3d3732"      # buttons / text boxes / hover
    GOOD, BAD, MUTED = "#86d993", "#ff8a7a", "#a39a8f"
    # muted brick reds: still a Pokedex, but easy on the eyes in a dark room
    BORDER, ACCENT, ACCENT_HOVER = "#332e2a", "#b4463c", "#c25248"
    ACCENT_SOFT, BORDER_SOFT, ACCENT_DEEP = "#e8a79c", "#5e564e", "#7a2f28"
    LID, LID_DARK = "#8f3129", "#6e251f"
    ON_ACCENT = "#ffffff"
    base_font = "Segoe UI" if IS_WIN else "TkDefaultFont"
    big = (base_font, 10)
    title_font = "Bahnschrift" if IS_WIN else base_font     # Windows' DIN-style face: reads like a device label
    head = (title_font, 19, "bold")
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    root.configure(bg=BG)
    if IS_WIN:
        def match_title_bar():
            import ctypes
            from ctypes import wintypes
            get_ancestor = ctypes.windll.user32.GetAncestor
            get_ancestor.argtypes = (wintypes.HWND, wintypes.UINT)
            get_ancestor.restype = wintypes.HWND
            hwnd = get_ancestor(root.winfo_id(), 2)  # GA_ROOT gets Tk's native window frame.
            set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
            set_attribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
            for attribute, color in ((35, BG), (36, FG)):  # Windows 11 caption and caption text colors.
                rgb = bytes.fromhex(color[1:])
                value = wintypes.DWORD(int.from_bytes(rgb, "little"))
                set_attribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))

        root.after_idle(match_title_bar)
    # Everything defaults to the card colour; only the page behind the cards uses BG.
    style.configure(".", font=big, background=CARD, foreground=FG, fieldbackground=INPUT, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, troughcolor=BG, insertcolor=FG, focuscolor=CARD)
    style.configure("Page.TFrame", background=BG)
    style.configure("Page.TLabel", background=BG)
    style.configure("Card.TFrame", background=CARD, relief="flat", borderwidth=0)
    style.configure("Bar.TFrame", background=CARD)
    style.configure("Bar.TFrame", background=CARD)
    style.configure("TButton", background=PANEL, width=0, padding=(12, 5), bordercolor=PANEL,
                    lightcolor=PANEL, darkcolor=PANEL, relief="flat")
    style.map("TButton", background=[("disabled", TILE), ("active", HOVER)], foreground=[("disabled", MUTED)],
              bordercolor=[("disabled", BORDER), ("active", HOVER)],
              lightcolor=[("active", HOVER)], darkcolor=[("active", HOVER)])
    style.configure("Ghost.TButton", background=CARD, foreground=MUTED, bordercolor=CARD,
                    lightcolor=CARD, darkcolor=CARD, padding=(10, 4))
    style.map("Ghost.TButton", background=[("active", PANEL)], foreground=[("active", FG), ("disabled", BORDER)],
              bordercolor=[("active", PANEL)], lightcolor=[("active", PANEL)], darkcolor=[("active", PANEL)])
    style.configure("Primary.TButton", background=ACCENT, foreground=ON_ACCENT, font=(base_font, 12, "bold"),
                    bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT, padding=(14, 10))
    style.map("Primary.TButton", background=[("disabled", PANEL), ("active", ACCENT_HOVER)],
              foreground=[("disabled", MUTED)], bordercolor=[("disabled", PANEL), ("active", ACCENT_HOVER)],
              lightcolor=[("disabled", PANEL), ("active", ACCENT_HOVER)],
              darkcolor=[("disabled", PANEL), ("active", ACCENT_HOVER)])
    style.configure("TCheckbutton", background=CARD, foreground=FG, padding=(0, 3))
    style.configure("TCheckbutton", indicatorforeground=ON_ACCENT, indicatormargin=(0, 0, 8, 0),
                    upperbordercolor=BORDER, lowerbordercolor=BORDER)
    style.map("TCheckbutton", background=[("active", CARD)], foreground=[("disabled", MUTED)],
              indicatorbackground=[("selected", ACCENT), ("!selected", INPUT)],
              upperbordercolor=[("selected", ACCENT)], lowerbordercolor=[("selected", ACCENT)])
    style.configure("TEntry", fieldbackground=INPUT, foreground=FG, padding=(8, 5),
                    selectbackground=ACCENT, selectforeground=ON_ACCENT)
    style.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])
    # slim scrollbars with no arrow buttons
    style.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    style.configure("Vertical.TScrollbar", background=PANEL, troughcolor=BG, bordercolor=BG, lightcolor=PANEL,
                    darkcolor=PANEL, gripcount=0, arrowsize=10, relief="flat")
    style.map("Vertical.TScrollbar", background=[("active", HOVER)], lightcolor=[("active", HOVER)],
              darkcolor=[("active", HOVER)])
    style.configure("TSeparator", background=BORDER)
    style.configure("Step.TLabel", font=(title_font, 12, "bold"))
    style.configure("Version.TLabel", background=PANEL, foreground=MUTED, font=(base_font, 9), padding=(8, 2))
    style.configure("Tile.TFrame", background=TILE)
    style.configure("Tile.TLabel", background=TILE)
    style.configure("TileGhost.TButton", background=TILE, foreground=MUTED, bordercolor=TILE, lightcolor=TILE,
                    darkcolor=TILE, padding=(6, 4))
    style.map("TileGhost.TButton", background=[("active", PANEL)], foreground=[("active", BAD), ("disabled", BORDER)],
              bordercolor=[("active", PANEL)], lightcolor=[("active", PANEL)], darkcolor=[("active", PANEL)])
    style.configure("Soft.TButton", background="#2f1d1a", foreground=ACCENT_SOFT, bordercolor="#2f1d1a",
                    lightcolor="#2f1d1a", darkcolor="#2f1d1a", padding=(14, 6), font=(base_font, 10, "bold"))
    style.map("Soft.TButton", background=[("active", "#40241f"), ("disabled", CARD)],
              foreground=[("active", "#ffffff"), ("disabled", MUTED)], bordercolor=[("active", "#40241f")],
              lightcolor=[("active", "#40241f")], darkcolor=[("active", "#40241f")])

    def card(parent, title, note=None):
        """A raised panel with a heading: one per step, so the window reads top to bottom."""
        f = ttk.Frame(parent, style="Card.TFrame", padding=(20, 16, 20, 18))
        f.pack(fill="x", pady=(0, 12))
        ttk.Label(f, text=title, style="Step.TLabel").pack(anchor="w")
        if note:
            ttk.Label(f, text=note, foreground=MUTED, wraplength=WRAP + 60).pack(anchor="w", pady=(2, 0))
        ttk.Frame(f, height=12).pack()
        return f

    # ---- custom drawn widgets: rounded buttons, switches, a slim progress bar ---------------------------
    def rounded(cv, x1, y1, x2, y2, r, **kw):
        pts = (x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1)
        return cv.create_polygon(pts, smooth=True, **kw)

    def pokeball(cv, cx, cy, rad, line, top="", bottom="", width=3, tag="ball"):
        if top:
            cv.create_arc(cx - rad, cy - rad, cx + rad, cy + rad, start=0, extent=180, fill=top, outline="", tags=tag)
        if bottom:
            cv.create_arc(cx - rad, cy - rad, cx + rad, cy + rad, start=180, extent=180, fill=bottom, outline="", tags=tag)
        cv.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, outline=line, width=width, tags=tag)
        cv.create_line(cx - rad, cy, cx + rad, cy, fill=line, width=width, tags=tag)
        k = rad * 0.32
        cv.create_oval(cx - k, cy - k, cx + k, cy + k, outline=line, width=width, fill=bottom or "", tags=tag)

    class PillButton(tk.Canvas):
        """The big red button: solid face over a darker lip, sinks when pressed. Knows text=, state=, command=."""
        def __init__(self, parent, text="", command=None, height=50, font=None, bg=CARD):
            self._text, self._cmd, self._state, self._hover, self._down = text, command, "normal", False, False
            self._font, self._h = font or (title_font, 13, "bold"), height
            tk.Canvas.__init__(self, parent, height=height, bg=bg, highlightthickness=0, borderwidth=0, cursor="hand2")
            self.bind("<Configure>", lambda e: self.draw())
            self.bind("<Enter>", lambda e: self._set(hover=True))
            self.bind("<Leave>", lambda e: self._set(hover=False, down=False))
            self.bind("<ButtonPress-1>", lambda e: self._set(down=True))
            self.bind("<ButtonRelease-1>", self._click)

        def _set(self, hover=None, down=None):
            if hover is not None:
                self._hover = hover
            if down is not None:
                self._down = down
            self.draw()

        def _click(self, e):
            was = self._down
            self._set(down=False)
            if was and self._state != "disabled" and self._cmd and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self._h:
                self._cmd()

        def draw(self):
            w, h = self.winfo_width(), self._h
            off = self._state != "disabled"
            key = (w, self._text, self._state, self._hover, self._down)
            if w < 4 or key == getattr(self, "_drawn", None):    # the label is re-set often; skip identical redraws
                return
            self._drawn = key
            self.delete("all")
            lip = 4
            sink = lip - 1 if (self._down and off) else 0
            face = (ACCENT_HOVER if self._hover else ACCENT) if off else PANEL
            rounded(self, 0, lip, w - 1, h - 1, 9, fill=ACCENT_DEEP if off else BORDER, outline="")
            rounded(self, 0, sink, w - 1, h - 1 - lip + sink, 9, fill=face, outline="")
            self.create_text(w // 2, (h - lip) // 2 + sink, text=self._text, fill="#fbf3ec" if off else MUTED,
                             font=self._font)
            tk.Canvas.configure(self, cursor="hand2" if off else "arrow")

        def configure(self, cnf=None, **kw):
            for k in ("text", "state", "command"):
                if k in kw:
                    setattr(self, "_cmd" if k == "command" else "_" + k, kw.pop(k))
            if cnf or kw:
                tk.Canvas.configure(self, cnf, **kw)
            self.draw()
        config = configure

    class Switch(tk.Canvas):
        """iOS-style on/off switch tied to a BooleanVar."""
        def __init__(self, parent, variable, bg=CARD):
            tk.Canvas.__init__(self, parent, width=46, height=26, bg=bg, highlightthickness=0, borderwidth=0,
                               cursor="hand2")
            self.var, self._state = variable, "normal"
            self.bind("<ButtonRelease-1>", lambda e: self.flip())
            variable.trace_add("write", lambda *_: self.draw())
            self.draw()

        def flip(self):
            if self._state != "disabled":
                self.var.set(not self.var.get())

        def draw(self):
            self.delete("all")
            on = bool(self.var.get())
            track = (ACCENT if on else BORDER) if self._state != "disabled" else PANEL
            rounded(self, 0, 0, 45, 25, 12, fill=track, outline=track)
            x = 33 if on else 13
            self.create_oval(x - 9, 4, x + 9, 22, fill="#ffffff" if self._state != "disabled" else MUTED, outline="")

        def configure(self, cnf=None, **kw):
            if "state" in kw:
                self._state = kw.pop("state")
            if cnf or kw:
                tk.Canvas.configure(self, cnf, **kw)
            self.draw()
        config = configure

    class Check(tk.Frame):
        """Square tick box drawn to match the switches (ttk's clam box draws an X)."""
        def __init__(self, parent, text, variable, command=None, bg=CARD):
            tk.Frame.__init__(self, parent, bg=bg, cursor="hand2")
            self.var, self.cmd = variable, command
            self.box = tk.Canvas(self, width=18, height=18, bg=bg, highlightthickness=0, cursor="hand2")
            self.box.pack(side="left", padx=(0, 9), pady=4)
            lbl = tk.Label(self, text=text, bg=bg, fg=FG, font=big, cursor="hand2")
            lbl.pack(side="left")
            for w in (self, self.box, lbl):
                w.bind("<Button-1>", self.flip)
            variable.trace_add("write", lambda *_: self.draw())
            self.draw()

        def flip(self, e=None):
            self.var.set(not self.var.get())
            if self.cmd:
                self.cmd()

        def draw(self):
            c = self.box
            c.delete("all")
            on = bool(self.var.get())
            rounded(c, 0, 0, 17, 17, 4, fill=ACCENT if on else INPUT, outline=ACCENT if on else BORDER_SOFT)
            if on:
                c.create_line(4, 9, 7.5, 12.5, 13.5, 5, fill="#ffffff", width=2, capstyle="round", joinstyle="round")

    class SlimBar(tk.Canvas):
        """Rounded progress bar: configure(value=0..100); color() changes the fill."""
        def __init__(self, parent):
            tk.Canvas.__init__(self, parent, height=8, bg=CARD, highlightthickness=0, borderwidth=0)
            self._value, self._color = 0.0, ACCENT
            self.bind("<Configure>", lambda e: self.draw())

        def color(self, c):
            self._color = c
            self.draw()

        def draw(self):
            self.delete("all")
            w = self.winfo_width()
            rounded(self, 0, 0, w - 1, 7, 4, fill=INPUT, outline=INPUT)
            fw = int((w - 1) * max(0.0, min(self._value, 100.0)) / 100.0)
            if fw > 8:
                rounded(self, 0, 0, fw, 7, 4, fill=self._color, outline=self._color)

        def configure(self, cnf=None, **kw):
            if "value" in kw:
                self._value = float(kw.pop("value"))
            if cnf or kw:
                tk.Canvas.configure(self, cnf, **kw)
            self.draw()
        config = configure

    # ---- layout: sidebar on the left, pages on the right, action bar pinned at the bottom ---------------
    lid = tk.Canvas(root, height=84, bg=BG, highlightthickness=0, borderwidth=0)
    lid.pack(side="top", fill="x")

    def draw_lid(e=None):
        """Pokedex top half: red lid with the big blue lens and three lights, stepping down on the right."""
        w = lid.winfo_width()
        lid.delete("all")
        ink, step = "#0c0a09", 264
        lid.create_polygon(0, 0, w, 0, w, 56, step + 28, 56, step, 80, 0, 80, fill=LID, outline="")
        lid.create_line(0, 80, step, 80, step + 28, 56, w + 2, 56, fill=ink, width=3)
        lid.create_oval(18, 12, 74, 68, fill="#f3eee6", outline=ink, width=3)      # lens ring
        lid.create_oval(26, 20, 66, 60, fill="#2f8fd8", outline=ink, width=2)      # lens
        lid.create_oval(33, 26, 45, 38, fill="#bfe6ff", outline="")                # glint
        for i, col in enumerate(("#ff4d3d", "#f6c744", "#5cc46b")):
            x = 92 + i * 20
            lid.create_oval(x, 14, x + 11, 25, fill=col, outline=ink, width=2)
        lid.create_text(91, 50, text="3DS Builder", anchor="w", fill="#f6ece2", font=(title_font, 18, "bold"))
        lid.create_text(w - 22, 28, text="v" + VERSION, anchor="e", fill="#e9c4bd", font=(base_font, 9, "bold"))
    lid.bind("<Configure>", draw_lid)
    sidebar = tk.Frame(root, bg=SIDE, width=196)
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)
    main = tk.Frame(root, bg=BG)
    main.pack(side="left", fill="both", expand=True)
    footer = ttk.Frame(main, style="Bar.TFrame", padding=(24, 14, 24, 16))
    footer.pack(side="bottom", fill="x")
    tk.Frame(main, bg=BORDER, height=1).pack(side="bottom", fill="x")
    scroll_canvas = tk.Canvas(main, highlightthickness=0, borderwidth=0, bg=BG)
    vbar = ttk.Scrollbar(main, orient="vertical", command=scroll_canvas.yview)
    scroll_canvas.configure(yscrollcommand=vbar.set)
    vbar.pack(side="right", fill="y")
    scroll_canvas.pack(side="left", fill="both", expand=True)
    outer = ttk.Frame(scroll_canvas, style="Page.TFrame", padding=(24, 22, 24, 12))
    # line the Build button up with the cards: the page loses the scrollbar's width on the right
    vbar.bind("<Configure>", lambda e: footer.configure(padding=(24, 14, 24 + e.width, 16)))
    outer_id = scroll_canvas.create_window((0, 0), window=outer, anchor="nw")
    outer.bind("<Configure>", lambda e: scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all")))
    scroll_canvas.bind("<Configure>", lambda e: scroll_canvas.itemconfigure(outer_id, width=e.width))

    def on_wheel(e):
        if getattr(e, "num", 0) == 4:
            d = -1
        elif getattr(e, "num", 0) == 5:
            d = 1
        else:
            d = -1 if e.delta > 0 else 1
        w = root.winfo_containing(e.x_root, e.y_root)
        if w is not None and w.winfo_class() == "Text":     # the log scrolls itself
            return
        scroll_canvas.yview_scroll(d * 3, "units")
    root.bind_all("<MouseWheel>", on_wheel)
    root.bind_all("<Button-4>", on_wheel)
    root.bind_all("<Button-5>", on_wheel)

    # sidebar: logo + navigation
    tk.Frame(sidebar, bg=SIDE, height=20).pack(fill="x")
    nav_items = {}

    def nav(key, glyph, label):
        row = tk.Frame(sidebar, bg=SIDE, cursor="hand2")
        row.pack(fill="x", padx=12, pady=1)
        mark = tk.Frame(row, bg=SIDE, width=3)
        mark.pack(side="left", fill="y")
        ico = tk.Frame(row, bg=SIDE, width=13)
        ico.pack(side="left")
        txt = tk.Label(row, text=label, bg=SIDE, fg=MUTED, font=(base_font, 10, "bold"), anchor="w", cursor="hand2")
        txt.pack(side="left", fill="x", expand=True, pady=9)
        nav_items[key] = (row, mark, ico, txt)
        for w in (row, ico, txt):
            w.bind("<Button-1>", lambda e, k=key: toggle(k, True) if k != "home" else toggle("home", True))
            w.bind("<Enter>", lambda e, k=key: paint_nav(hover=k))
            w.bind("<Leave>", lambda e: paint_nav())

    nav("home", "\u25b6", "Build")
    nav("details", "\u2630", "Build log")
    nav("help", "\u271a", "Troubleshooting")
    nav("adv", "\u2699", "Advanced")
    page = {"now": "home"}

    def paint_nav(hover=None):
        for key, (row, mark, ico, txt) in nav_items.items():
            sel = key == page["now"]
            bg = PANEL if sel else (HOVER_SIDE if key == hover else SIDE)
            for w in (row, ico, txt):
                w.configure(bg=bg)
            mark.configure(bg=ACCENT if sel else bg)
            txt.configure(fg=FG if sel else MUTED)

    side_note = tk.Label(sidebar, text="Builds the latest version\nof each game from GitHub.", bg=SIDE, fg=BORDER_SOFT,
                         font=(base_font, 8), justify="left", anchor="w")
    side_note.pack(side="bottom", fill="x", padx=27, pady=16)

    # home page ---------------------------------------------------------------------------------------
    home = ttk.Frame(outer, style="Page.TFrame")
    home.pack(fill="x")
    ttk.Label(home, text="Build", font=head, style="Page.TLabel").pack(anchor="w")
    ttk.Label(home, text="Add your game files, plug in your SD card, press the red button.", foreground=MUTED,
              style="Page.TLabel").pack(anchor="w", pady=(2, 18))

    checks = {}
    boxes = {}

    def field(parent, key, title, kind, pick_label="Browse...", *, show_title=True):
        box = ttk.Frame(parent)
        box.pack(fill="x", pady=(0, 8))
        boxes[key] = box
        if show_title:
            ttk.Label(box, text=title, wraplength=WRAP + 60).pack(anchor="w", pady=(0, 3))
        row = ttk.Frame(box)
        row.pack(fill="x")
        ent = ttk.Entry(row, textvariable=vars_[key], font=big)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 6))
        vars_[key].trace_add("write", lambda *_: ent.after(50, lambda: ent.xview("end")))   # show the file name end
        ent.after(300, lambda: ent.xview("end"))

        def pick():
            if kind == "dir":
                p = filedialog.askdirectory(title=title)
            else:
                p = filedialog.askopenfilename(title=title, filetypes=GAME_FILETYPES + [("All files", "*.*")])
            if p:
                vars_[key].set(os.path.normpath(p) if IS_WIN else p)
        ttk.Button(row, text=pick_label, command=pick).pack(side="left")
        if key != "out":
            msg = ttk.Label(box, text="", wraplength=WRAP)
            msg.pack(anchor="w", pady=(3, 0))
            checks[key] = msg
        return row

    games_card = card(home, "Games")

    def choose_games():
        files = filedialog.askopenfilenames(title="Choose your Pokemon game files", filetypes=GAME_FILETYPES)
        if not files:
            return
        selected = {}
        skipped = []
        for path in files:
            try:
                game = identify_game_file(path)
            except OSError:
                skipped.append("%s could not be opened." % os.path.basename(path))
                continue
            if not game:
                skipped.append("%s is not a supported Pokemon game." % os.path.basename(path))
            elif game in selected:
                skipped.append("Only one %s file can be used. Skipped %s." % (GAMES[game]["name"], os.path.basename(path)))
            else:
                selected[game] = path
        for game, path in selected.items():
            vars_[game].set(os.path.normpath(path) if IS_WIN else path)
            # with "Black 2 sprites" ticked, a Black 2 / White 2 file is for the sprites unless that game is ticked too
            if not (want_b2spr.get() and game in ("black2", "white2")):
                game_choices[game].set(True)
        if skipped:
            file_note.configure(text="\n".join(skipped))
            file_note.pack(anchor="w", before=games_area, pady=(0, 6))
        else:
            file_note.pack_forget()

    def remove_game(game):
        vars_[game].set("")
        game_choices[game].set(False)

    def replace_game(game, title):
        p = filedialog.askopenfilename(title=title, filetypes=GAME_FILETYPES + [("All files", "*.*")])
        if p:
            vars_[game].set(os.path.normpath(p) if IS_WIN else p)

    game_choices = dict(wants)
    file_note = ttk.Label(games_card, text="", foreground=BAD, wraplength=WRAP)
    games_area = ttk.Frame(games_card)
    games_area.pack(fill="x")

    # empty state: a dashed drop-zone style box that opens the file picker
    empty = tk.Canvas(games_area, height=96, bg=CARD, highlightthickness=0, cursor="hand2")

    def draw_empty(e=None):
        empty.delete("all")
        w = empty.winfo_width()
        if w < 10:
            return
        empty.create_rectangle(1, 1, w - 2, 94, outline=BORDER, dash=(6, 4), width=1)
        pokeball(empty, w // 2, 32, 13, MUTED, width=2)
        empty.create_text(w // 2, 66, text="No games yet. Click to add your game files.", fill=MUTED,
                          font=(base_font, 10))
    empty.bind("<Configure>", draw_empty)
    empty.bind("<Button-1>", lambda e: choose_games() if not st["busy"] else None)

    def tile(key, title, short, color, ink):
        box = ttk.Frame(games_area, style="Tile.TFrame", padding=(12, 10))
        boxes[key] = box
        badge = tk.Canvas(box, width=42, height=42, bg=TILE, highlightthickness=0)
        badge.pack(side="left", padx=(0, 12))
        rounded(badge, 0, 0, 41, 41, 7, fill=color, outline=color)
        badge.create_text(21, 21, text=short, fill=ink, font=(base_font, 11, "bold"))
        body = ttk.Frame(box, style="Tile.TFrame")
        body.pack(side="left", fill="x", expand=True)
        ttk.Label(body, text=GAMES[key]["name"], style="Tile.TLabel", font=(title_font, 12, "bold")).pack(anchor="w")
        name = ttk.Label(body, text="", style="Tile.TLabel", foreground=MUTED, font=(base_font, 9))
        name.pack(anchor="w")
        vars_[key].trace_add("write", lambda *_: name.configure(text=os.path.basename(vars_[key].get().strip().strip('"'))
                                                                or "No file chosen"))
        name.configure(text=os.path.basename(vars_[key].get().strip().strip('"')) or "No file chosen")
        msg = ttk.Label(body, text="", style="Tile.TLabel", wraplength=WRAP - 120)
        msg.pack(anchor="w", pady=(2, 0))
        checks[key] = msg
        ttk.Button(box, text="\u2715", style="TileGhost.TButton", width=2,
                   command=lambda: remove_game(key)).pack(side="right", padx=(4, 0))
        ttk.Button(box, text="Replace", command=lambda: replace_game(key, title)).pack(side="right")

    for key, title, short, color, ink in (
            ("platinum", "Platinum game file (.nds, US Rev 1)", "Pt", "#8d8a93", "#ffffff"),
            ("soulsilver", "SoulSilver game file (.nds, US)", "SS", "#c3cbd6", "#26405e"),
            ("heartgold", "HeartGold game file (.nds, US, experimental)", "HG", "#d9a521", "#3b2600"),
            ("pinball", "Pinball: Ruby & Sapphire game file (.gba, US, experimental)", "PB", "#3d6fb6", "#ffffff"),
            ("black2", "Black 2 game file (.nds, US, early port)", "B2", "#0c0a09", "#5fb3e8"),
            ("white2", "White 2 game file (.nds, US, early port)", "W2", "#efe9df", "#b3261e")):
        tile(key, title, short, color, ink)

    choose_btn = ttk.Button(games_card, text="+  Add game files", style="Soft.TButton", command=choose_games)
    choose_btn.pack(anchor="w", pady=(4, 0))

    def do_autofind(*_):
        if not autofind.get():
            return
        for g in GAMES:
            if not vars_[g].get().strip():
                f = find_nds(g)
                if f:
                    vars_[g].set(os.path.normpath(f) if IS_WIN else f)

    opts_card = card(home, "Options")
    switches = {}

    def option(key, var, title, note):
        if switches:
            tk.Frame(opts_card, bg=BORDER, height=1).pack(fill="x", pady=2)
        row = ttk.Frame(opts_card)
        row.pack(fill="x", pady=8)
        sw = Switch(row, var)
        sw.pack(side="right", padx=(12, 0))
        text = ttk.Frame(row)
        text.pack(side="left", fill="x", expand=True)
        ttk.Label(text, text=title, font=(base_font, 10, "bold")).pack(anchor="w")
        ttk.Label(text, text=note, foreground=MUTED, wraplength=WRAP - 40).pack(anchor="w")
        switches[key] = sw
        return sw

    option("cia", want_cia, "HOME Menu installer", "Also make a .cia you can install with FBI.")
    low_memory_btn = option("low_memory", low_memory, "Use less memory",
                            "Slower, but safer on PCs with little RAM.")
    option("b2spr", want_b2spr, "Black 2 sprites for SoulSilver / HeartGold",
           "Made from your Black 2 or White 2 file. Turn on only this to make just the sprites.")

    sd_card = card(home, "SD card", "Optional. Without one, the build is saved to your PC.")
    sd_row = field(sd_card, "sd", "Choose the SD card", "dir", "Browse", show_title=False)

    def find_sd():
        cards = find_sd_cards()
        if len(cards) == 1:
            vars_["sd"].set(cards[0])
        elif cards:
            messagebox.showinfo("Choose an SD card", "More than one 3DS card was found: %s. Use Browse to pick one." %
                                ", ".join(cards))
        else:
            messagebox.showinfo("SD card", "No 3DS SD card found. Plug it in (it has a 'Nintendo 3DS' folder) and try again, "
                                           "or use Browse.")
    ttk.Button(sd_row, text="Find", command=find_sd).pack(side="left", padx=(6, 0))
    ttk.Button(sd_row, text="\u2715", style="Ghost.TButton", width=2,
               command=lambda: vars_["sd"].set("")).pack(side="left", padx=(4, 0))
    go = PillButton(footer, text="", command=lambda: start("auto"))
    go.pack(fill="x")

    def check_newer():
        release = newer_release()
        if release:
            q.put(("newer", release, None))
    threading.Thread(target=check_newer, daemon=True).start()

    pct_var = tk.StringVar(value="")
    progress = ttk.Frame(footer)
    ttk.Label(progress, textvariable=pct_var, font=(base_font, 10, "bold")).pack(anchor="w", pady=(0, 4))
    prog = SlimBar(progress)
    prog.pack(fill="x")
    ttk.Label(progress, textvariable=activity, foreground=MUTED, wraplength=WRAP + 60).pack(anchor="w", pady=(4, 0))
    anim = {"target": 0.0, "shown": 0.0, "spin": 0}

    def bar_color(col):
        prog.color(col)

    def set_target(v, jump=False):
        anim["target"] = float(v)
        if jump:
            anim["shown"] = float(v)

    def animate():
        """Glide the bar toward its target so it moves smoothly instead of jumping; show percent and a spinner."""
        d = anim["target"] - anim["shown"]
        anim["shown"] = anim["target"] if abs(d) < 0.15 else anim["shown"] + d * 0.12
        prog.configure(value=anim["shown"])
        if st["busy"]:
            anim["spin"] += 1
            sp = "\u25d0\u25d3\u25d1\u25d2"[(anim["spin"] // 3) % 4]
            pct_var.set("%s  %d%%   %s" % (sp, int(anim["shown"]), st["step_name"]))
        root.after(60, animate)
    toolbar = ttk.Frame(footer)
    toolbar.pack(fill="x", pady=(8, 0))
    cancel_btn = ttk.Button(toolbar, text="Cancel", command=lambda: cancel())
    update_btn = ttk.Button(toolbar, style="Soft.TButton")
    ttk.Label(progress, textvariable=status, wraplength=WRAP + 60).pack(anchor="w")

    banner = tk.Label(footer, text="", font=(base_font, 10, "bold"), wraplength=WRAP + 120, justify="left", anchor="w",
                      padx=14, pady=10)
    brow = ttk.Frame(footer)

    def copy_details():
        text = log.get("1.0", "end")
        root.clipboard_clear()
        root.clipboard_append(text)
        messagebox.showinfo("Copied", "The details are copied. Paste them into a GitHub issue for the game you were building (or to an AI helper).\nThey are also saved in:\n" + LAST_LOG)

    def open_folder(p):
        try:
            if IS_WIN:
                if p.startswith("/"):    # a path inside WSL: ask WSL for its \\wsl.localhost\... name
                    r = subprocess.run(["wsl.exe", "--", "wslpath", "-w", p], capture_output=True, timeout=30,
                                       creationflags=NO_WINDOW)
                    p = r.stdout.decode("utf-8", "replace").strip() or p
                os.startfile(p)
            else:
                subprocess.Popen(["xdg-open", p])
        except Exception as e:
            messagebox.showinfo("Folder", "%s\n\n(%s)" % (p, e))
    ttk.Button(brow, text="Copy details for help", command=copy_details).pack(side="left")
    open_btn = ttk.Button(brow, text="Open output folder")
    recovery_btn = ttk.Button(brow)

    # ---- other pages: Advanced, Troubleshooting, Build log ------------------------------------------------
    def page_title(parent, title, note):
        ttk.Label(parent, text=title, font=head, style="Page.TLabel").pack(anchor="w")
        ttk.Label(parent, text=note, foreground=MUTED, style="Page.TLabel", wraplength=WRAP + 120).pack(anchor="w", pady=(2, 18))

    adv = ttk.Frame(outer, style="Page.TFrame")
    page_title(adv, "Advanced", "Settings most people never need.")
    adv_games = card(adv, "Manual game selection")
    choices = ttk.Frame(adv_games)
    choices.pack(fill="x", pady=(2, 6))
    for game, var in wants:
        i = [g for g, _ in wants].index(game)
        Check(choices, GAMES[game]["name"], var).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 28))
    Check(adv_games, "Look for files in Downloads, Desktop and Documents", autofind,
          command=do_autofind).pack(anchor="w", pady=(0, 10))

    def pick_followers():
        path = filedialog.askopenfilename(title="Choose SoulSilver for Platinum's following Pokemon",
                                          filetypes=[("DS game files", "*.nds")])
        if path:
            vars_["soulsilver"].set(os.path.normpath(path) if IS_WIN else path)

    followers_btn = ttk.Button(adv_games, text="Add SoulSilver for Platinum followers…", command=pick_followers)
    followers_btn.pack(anchor="w", pady=(0, 8))
    field(adv_games, "fanpack", "Follower sprite pack for Black 2 / White 2 (.rar or .zip, optional — credited fan-made follower sprites)", "file", "Browse…")

    adv_out = card(adv, "Output")
    field(adv_out, "out", "Output folder (builds are saved here)", "dir")
    Check(adv_out, "Offline: skip game updates during a normal build", offline).pack(anchor="w", pady=(4, 0))
    Check(adv_out, "Also apply the older Platinum patches/*.patch", legacy).pack(anchor="w")

    def do_clean_boot():
        gone = clean_boot_entries()
        messagebox.showinfo("Boot entries", ("Removed:\n  " + "\n  ".join(gone)) if gone else
                            "Nothing to remove: this builder has nothing set to start at boot.")
    if IS_WIN:
        ttk.Button(adv_out, text="Clean up boot entries (stops it from starting at boot)", command=do_clean_boot).pack(anchor="w", pady=(6, 0))

    adv_proj = card(adv, "Project folders", "Leave empty and the builder downloads them for you (into your Linux/WSL home).")
    field(adv_proj, "repo", "Platinum project folder (3ds-platinum)", "dir")
    field(adv_proj, "ssrepo", "SoulSilver project folder (Pokemon-Soulsilver-New3ds)", "dir")
    field(adv_proj, "hgrepo", "HeartGold project folder (Pokemon-HeartGold-New3ds, its own copy of the SoulSilver project)", "dir")
    field(adv_proj, "pbrepo", "Pinball project folder (Pokemon-Pinball-New3ds)", "dir")
    field(adv_proj, "b2w2repo", "Black 2 / White 2 project folder (Pokemon-Black2-White2-New3ds, one folder for both games)", "dir")

    help_panel = ttk.Frame(outer, style="Page.TFrame")
    page_title(help_panel, "Troubleshooting", "If a build fails, start with Check setup.")
    help_card = card(help_panel, "Fix-it tools")
    maintenance_buttons = []

    def add_actions(parent, actions):
        rows = ttk.Frame(parent)
        rows.pack(fill="x", pady=(4, 0))
        rows.columnconfigure(1, weight=1)
        for i, (label, pipe, description) in enumerate(actions):
            button = ttk.Button(rows, text=label, command=lambda p=pipe: start(p))
            button.grid(row=i, column=0, sticky="ew", pady=3)
            ttk.Label(rows, text=description, foreground=MUTED, wraplength=320, justify="left").grid(
                row=i, column=1, sticky="w", padx=(12, 0))
            maintenance_buttons.append(button)

    add_actions(help_card, (
        ("Check setup", "check", "See which tools or requirements are missing."),
        ("Repair tools", "install", "Install missing compilers and Python modules."),
        ("Reset build cache…", "cleantree", "Clear temporary build files. The next build takes longer."),
        ("Delete old builds…", "clean", "Review old build outputs before removing them."),
    ))
    adv_runs = card(adv, "Other ways to build")
    add_actions(adv_runs, (
        ("Update and build", "update", "Check GitHub even when Offline is selected."),
        ("Quick rebuild", "quick", "Relink after a small local edit."),
        ("Full build…", "full", "Run the full build steps for the selected games."),
        ("Test Platinum patches", "test", "Check whether local Platinum patches still apply."),
    ))

    log_page = ttk.Frame(outer, style="Page.TFrame")
    log_head = ttk.Frame(log_page, style="Page.TFrame")
    log_head.pack(fill="x")
    ttk.Label(log_head, text="Build log", font=head, style="Page.TLabel").pack(side="left")
    ttk.Button(log_head, text="Copy log", style="Soft.TButton", command=copy_details).pack(side="right")
    ttk.Label(log_page, text="Everything the last run printed. Also saved as " + os.path.basename(LAST_LOG) + ".",
              foreground=MUTED, style="Page.TLabel", wraplength=WRAP + 120).pack(anchor="w", pady=(2, 18))
    logf = ttk.Frame(log_page, style="Card.TFrame", padding=1)
    logf.pack(fill="both", expand=True)
    log = tk.Text(logf, wrap="word", height=26, bg=INPUT, fg="#c9d1d9", insertbackground=FG, relief="flat",
                  borderwidth=0, highlightthickness=0, padx=12, pady=10, selectbackground=ACCENT,
                  font=("Consolas" if IS_WIN else "monospace", 9))
    sb = ttk.Scrollbar(logf, command=log.yview)
    log.configure(yscrollcommand=sb.set, state="disabled")
    sb.pack(side="right", fill="y")
    log.pack(side="left", fill="both", expand=True)
    log.tag_configure("bad", foreground="#ff7b72")
    log.tag_configure("good", foreground="#7ee787")
    pages = {"home": home, "details": log_page, "help": help_panel, "adv": adv}

    def toggle(which, force=None):
        """Show one page. Clicking the page you are on (or force=False) goes back to Build."""
        on = (page["now"] != which) if force is None else force
        want = which if on else "home"
        for key, frame in pages.items():
            if key == want:
                frame.pack(fill="both" if key == "details" else "x", expand=(key == "details"))
            else:
                frame.pack_forget()
        page["now"] = want
        paint_nav()
        root.update_idletasks()
        scroll_canvas.yview_moveto(0)
    paint_nav()

    def emit(text, tag=None):
        log.configure(state="normal")
        log.insert("end", text, tag)
        log.see("end")
        log.configure(state="disabled")

    def show_banner(ok, text, folder="", recovery=None):
        banner.configure(text=text, bg="#12261a" if ok else "#2d1418", fg=GOOD if ok else BAD)
        banner.pack(fill="x", pady=(0, 6), before=go)
        brow.pack(fill="x", pady=(0, 8), before=go)
        if folder:
            open_btn.configure(command=lambda: open_folder(folder))
            open_btn.pack(side="left", padx=(6, 0))
        else:
            open_btn.pack_forget()
        if recovery:
            label, pipe = recovery
            recovery_btn.configure(text=label, command=lambda: start(pipe))
            recovery_btn.pack(side="left", padx=(6, 0))
        else:
            recovery_btn.pack_forget()

    def hide_banner():
        banner.pack_forget()
        brow.pack_forget()

    # ---- live checks next to each box ------------------------------------------------------------------
    rom_cache, rom_pending = {}, set()

    def set_check(key, ok, text):
        checks[key].configure(text=(("\u2714 " if ok else "\u2716 ") if ok is not None else "") + text,
                              foreground=GOOD if ok else (BAD if ok is False else MUTED))

    def check_rom(key):
        p = vars_[key].get().strip().strip('"')
        if not p:
            set_check(key, None, "Required for this game." if dict(wants)[key].get() else "")
            return
        followers = key == "soulsilver" and not want_ss.get()
        check = (p, key, followers)
        if check in rom_cache:
            set_check(key, *rom_cache[check])
            return
        set_check(key, None, "Checking the file...")
        if check in rom_pending:
            return
        rom_pending.add(check)

        def work():
            try:
                result = rom_report(p, key, for_followers=followers)
            except OSError as e:
                result = False, "Cannot read that file (%s)." % e.strerror
            q.put(("recheck", check, result))
        threading.Thread(target=work, daemon=True).start()

    def update_build_button():
        c = current_cfg()
        checks_needed = chosen_roms(c)
        enabled = False
        if not checks_needed or any(not path for path, _, _ in checks_needed):
            label = "Choose game files first"
        elif any(check not in rom_cache for check in checks_needed):
            label = "Checking game files…"
        elif any(not rom_cache[check][0] for check in checks_needed):
            label = "Replace or remove the invalid file"
        else:
            label = "Build and install to SD" if c["sd"] else "Build and save to PC"
            enabled = not st["busy"]
        go.configure(text=label, state="normal" if enabled else "disabled")

    def refresh(*_):
        for key, var in wants:
            # A saved SoulSilver file can also be used for Platinum's optional followers.
            sprites = want_b2spr.get() and ((key == "black2" and not (vars_["white2"].get().strip() and not vars_["black2"].get().strip()))
                                            or (key == "white2" and vars_["white2"].get().strip() and not vars_["black2"].get().strip()))
            if var.get() or sprites or (key == "soulsilver" and want_plat.get() and vars_[key].get().strip()):
                boxes[key].pack(fill="x", pady=(0, 8))
                check_rom(key)
            else:
                boxes[key].pack_forget()
        if any(boxes[k].winfo_manager() for k, _ in wants):
            empty.pack_forget()
        else:
            empty.pack(fill="x", pady=(0, 6))
        followers_btn.configure(state="normal" if want_plat.get() and not want_ss.get() else "disabled")
        update_build_button()
        set_check("sd", *sd_report(vars_["sd"].get().strip().strip('"')))
        set_check("repo", *project_report(vars_["repo"].get().strip().strip('"'), "platinum"))
        set_check("ssrepo", *project_report(vars_["ssrepo"].get().strip().strip('"'), "soulsilver"))
        set_check("hgrepo", *project_report(vars_["hgrepo"].get().strip().strip('"'), "heartgold"))
        set_check("pbrepo", *project_report(vars_["pbrepo"].get().strip().strip('"'), "pinball"))
        set_check("b2w2repo", *project_report(vars_["b2w2repo"].get().strip().strip('"'), "black2"))
    for k in FIELDS:
        vars_[k].trace_add("write", refresh)
    want_plat.trace_add("write", refresh)
    want_ss.trace_add("write", refresh)
    want_hg.trace_add("write", refresh)
    want_pb.trace_add("write", refresh)
    want_b2.trace_add("write", refresh)
    want_w2.trace_add("write", refresh)
    want_b2spr.trace_add("write", refresh)
    want_cia.trace_add("write", refresh)

    # ---- running -------------------------------------------------------------------------------------
    def current_cfg():
        c = {k: vars_[k].get().strip().strip('"') for k in FIELDS}
        c["want_plat"], c["want_ss"], c["want_hg"], c["cia"] = want_plat.get(), want_ss.get(), want_hg.get(), want_cia.get()
        c["want_pb"] = want_pb.get()
        c["want_b2"], c["want_w2"] = want_b2.get(), want_w2.get()
        c["want_b2spr"] = want_b2spr.get()
        c["offline"] = offline.get()
        c["low_memory"] = low_memory.get()
        c["autofind"] = autofind.get()
        c["legacy"] = legacy.get()
        c["out"] = c.get("out") or DEFAULT_OUT
        return c

    def set_busy(b):
        st["busy"] = b
        for x in maintenance_buttons:
            x.configure(state="disabled" if b else "normal")
        choose_btn.configure(state="disabled" if b else "normal")
        low_memory_btn.configure(state="disabled" if b else "normal")
        update_build_button()
        if b:
            progress.pack(fill="x", before=toolbar, pady=(10, 0))
            update_btn.pack_forget()
            if not st.get("updating"):
                cancel_btn.pack(side="right")
        else:
            progress.pack_forget()
            cancel_btn.pack_forget()
            if st.get("update"):
                update_btn.pack(side="right")

    def start_update(release):
        if st["busy"]:
            return
        asset = update_asset(release) if IS_WIN and getattr(sys, "frozen", False) else None
        if not asset:
            webbrowser.open(RELEASES_PAGE)
            return
        st["updating"] = True
        hide_banner()
        set_busy(True)
        pct_var.set("")
        set_target(0, True)
        activity.set("")
        status.set("Downloading %s…" % release["tag_name"])

        def download():
            try:
                staged = stage_update(asset, sys.executable)
            except OSError as exc:
                q.put(("update_error", str(exc), None))
            else:
                q.put(("update_ready", staged, None))

        threading.Thread(target=download, daemon=True).start()

    def update_failed(message):
        st["updating"] = False
        set_busy(False)
        show_banner(False, "The update could not be installed. " + message)

    def cancel():
        st["cancel"] = True
        status.set("Stopping...")
        try:
            subprocess.run(cancel_command(), capture_output=True, timeout=30, creationflags=NO_WINDOW)
        except Exception:
            pass
        p = st["proc"]
        if p and p.poll() is None:
            p.terminate()

    def run_argv(argv, label, game=None):
        """Run one script call. Returns (ok, lines of ##NEED, exit code)."""
        q.put(("log", "\n$ " + label + "\n", None))
        try:
            p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        except OSError as e:
            q.put(("log", "Could not start: %s\n" % e, "bad"))
            return False, [], 1
        st["proc"] = p
        needs = []
        for raw in iter(p.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").replace("\x00", "")
            if line.startswith("##STEP:"):
                _, name, what = line.strip().split(":", 2)
                if what == "START":
                    q.put(("step", name, None))
                elif what == "FAIL":
                    st["failed"] = name
                    q.put(("log", "FAILED: %s\n" % FRIENDLY.get(name, name), "bad"))
                elif what == "OK":
                    q.put(("stepdone", name, None))
                continue
            if line.startswith("##NEED:"):
                needs.append(line.strip()[7:])
                continue
            if line.startswith("##HINT:"):
                st["hint"] = line.strip()[7:]
                continue
            if line.startswith("##CLEAN:"):
                st.setdefault("clean", []).append(line.strip()[8:])
                continue
            if line.startswith("##NEWS:"):
                continue
            if line.startswith("##HEAD:"):
                _, g, rest = line.strip().split(":", 2)
                sha, date, title = (rest.split(" ", 2) + ["", ""])[:3]
                st.setdefault("head", {})[g] = (sha, date, title)
                continue
            if line.startswith("##REMOTE:"):
                _, g, sha = line.strip().split(":", 2)
                st.setdefault("remote", {})[g] = sha
                continue
            if line.startswith("##PROJECT:") and game:
                st["project"][game] = line.strip()[10:]
                q.put(("project", game, line.strip()[10:]))
                continue
            if line.startswith("##INSTALLED:"):
                st["installed"].append((game, line.strip()[12:]))
                continue
            if line.startswith("##DONE:"):
                continue
            tag = "bad" if line.startswith(("ERROR", "  [MISSING]", "  CONFLICT", "  FAIL")) else \
                  ("good" if line.startswith(("  [ok]", "  new", "  updated", "  removed")) else None)
            if line.strip():
                st["last"] = line.strip()
            q.put(("log", line, tag))
        rc = p.wait()
        return rc == 0 and not st["cancel"], needs, rc

    def run_steps(c, game, needs_root, steps):
        ok, needs, _ = run_argv(build_command(c, needs_root, steps, c["legacy"], game),
                                "%s: %s%s" % (GAMES[game]["name"], " ".join(steps), " (as admin)" if needs_root else ""), game)
        return ok, needs

    def fetch(c, game):
        """Download / update the game's project folder. Fills c[repo] with where it ended up."""
        ok, _, rc = run_argv(get_command(c, game), "download the %s project" % GAMES[game]["name"], game)
        if not ok and rc == 3 and not st["cancel"]:       # git itself is missing
            ok, _, _ = run_argv(get_command(c, game, "ensure-git", True), "install git (as admin)")
            if ok:
                ok, _, rc = run_argv(get_command(c, game), "download the %s project" % GAMES[game]["name"], game)
        if ok and game in st["project"]:
            c[GAMES[game]["repo"]] = st["project"][game]
        return ok

    def clean_worker(c):
        st["clean"] = []
        cc = dict(c)
        for g in selected_games(c):
            if c[GAMES[g]["repo"]]:
                run_argv(wrap_script("export P3DS_CLEAN_DRY=1; " + build_command(cc, False, ["clean"], False, g)[-1], False),
                         "list old files (%s)" % GAMES[g]["name"], g)
        items = list(st["clean"])
        ans = queue.Queue()
        q.put(("askclean", items, ans))
        if ans.get():
            for g in selected_games(c):
                if c[GAMES[g]["repo"]]:
                    run_argv(build_command(cc, False, ["clean"], False, g), "clean up (%s)" % GAMES[g]["name"], g)
        q.put(("done", True, "clean"))

    def worker(pipe, c):
        if pipe == "clean":
            return clean_worker(c)
        ok = build_once(pipe, c)
        # Right before copying: is the project still the newest on GitHub? If something was pushed during the build,
        # update and do a quick rebuild (at most 2 times), so the user always gets the latest version.
        tries = 0
        while ok and pipe == "auto" and not c.get("offline") and not st["cancel"] and tries < 2:
            st["remote"] = {}
            newer = []
            for g in selected_games(c):
                env = dict(c, offline=True)       # offline: only look, do not change the clone
                run_argv(wrap_script("export P3DS_CHECK_REMOTE=1; " + get_command(env, g)[-1], False),
                         "check GitHub for newer %s code" % GAMES[g]["name"], g)
                r, h = st["remote"].get(g), st.get("head", {}).get(g, ("",))[0]
                if r and h and r != h:
                    newer.append(g)
            if not newer:
                break
            tries += 1
            q.put(("log", "\nNew game code was pushed during the build - updating and rebuilding (%d of 2)...\n" % tries, None))
            ok = build_once(pipe, c)
        if ok:
            ok = copy_to_sd(pipe, c)
        q.put(("done", ok, pipe))

    def copy_to_sd(pipe, c):
        ok = True
        if IS_WIN and c.get("sd") and pipe in ("auto", "full", "quick") and not st["cancel"] and sprites_only(c):
            q.put(("log", "\n$ copy the Black 2 sprites to the SD card (from Windows)\n", None))
            q.put(("step", "deploy", None))
            good, msg, d = sd_copy_b2sprites(c["out"], c["sd"], lambda t: q.put(("log", t, None)))
            if not good:
                st["hint"], st["failed"] = msg, "deploy"
                q.put(("log", "ERROR: " + msg + "\n", "bad"))
                return False
            st["installed"].append(("", d))
            return True
        if IS_WIN and c.get("sd") and pipe in ("auto", "full", "quick") and not st["cancel"]:
            for g in selected_games(c):
                if st["cancel"]:
                    return False
                q.put(("log", "\n$ copy %s to the SD card (from Windows)\n" % GAMES[g]["name"], None))
                q.put(("step", "deploy", None))
                good, msg, d = sd_copy(g, c["out"], c["sd"], c.get(g), lambda t: q.put(("log", t, None)),
                                       include_cia=c["cia"])
                if not good:
                    st["hint"], st["failed"] = msg, "deploy"
                    q.put(("log", "ERROR: " + msg + "\n", "bad"))
                    return False
                st["installed"].append((g, d))
        return ok

    def build_once(pipe, c):
        ok = True
        if pipe == "check":
            q.put(("log", "This PC:\n", None))
            for good, text in pc_report(c["out"]):
                q.put(("log", "  [%s] %s\n" % ("ok" if good else "MISSING", text), "good" if good else "bad"))
        games = run_games(c)
        plans = []      # (game, needs_root, steps)
        if pipe in ("auto", "full", "quick", "check", "install", "test", "cleantree"):
            if pipe == "test":
                games = [g for g in games if g == "platinum"]
            if pipe == "install":
                games = games[-1:]      # one tool install serves both (the SoulSilver one installs the superset)
            for g in games:
                if pipe == "auto" or not c[GAMES[g]["repo"]]:
                    if not fetch(c, g):
                        ok = False
                        break
            for g in games if ok else []:
                needs = []
                if pipe == "auto":
                    ok, needs = run_steps(c, g, False, ["needs"])
                    if not ok:
                        break
                    miss = [NEED_TEXT[n] for n in needs if n in NEED_TEXT]
                    q.put(("log", ("%s: still needed: %s.\n" % (GAMES[g]["name"], "; ".join(miss))) if miss else
                           "%s: everything it needs is already installed.\n" % GAMES[g]["name"], None))
                    if "full" in needs and not sprites_only(c):
                        q.put(("log", "First build of %s: this one takes a long time. Later builds are quick.\n" % GAMES[g]["name"], None))
                for root_needed, steps in plan_for(g, pipe, c, needs):
                    plans.append((g, root_needed, steps))
        # the root steps (tool install) go first, and the tools are installed only once for both games
        ordered, seen_setup = [], False
        for g, rt, steps in [p for p in plans if p[1]]:
            if "setup" in steps:
                if seen_setup:
                    steps = ["link"] if g == "platinum" else []
                seen_setup = True
            if steps:
                ordered.append((g, rt, steps))
        ordered += [p for p in plans if not p[1]]
        st["planned"] = sum(len(s) for _, _, s in ordered)
        st["done_steps"] = 0
        st["plan_w"] = sum(STEP_WEIGHT.get(x, 2) for _, _, s in ordered for x in s)
        st["done_w"] = 0
        for g, rt, steps in ordered:
            if not ok or st["cancel"]:
                ok = False
                break
            ok, _ = run_steps(c, g, rt, steps)
        return ok

    def wsl_virt_help():
        """WSL is installed but Windows will not start it: explain and offer the fix (no more restart loops)."""
        said = wsl_probe_text()[:400]
        if messagebox.askyesno("WSL cannot start", "WSL is installed, but Windows cannot start it: virtualization is not "
                               "available to Windows. Restarting again will not fix this.\n\nWindows says:\n" + said +
                               "\n\nThis is common on PCs set up for VirtualBox or VMware. The builder can turn on the two Windows "
                               "settings WSL needs (Virtual Machine Platform, and Windows' own hypervisor). It is reversible. "
                               "Older VirtualBox/VMware may need an update afterwards.\n\nTurn them on now? "
                               "(Windows asks for permission; then restart once.)"):
            status.set("Turning on the Windows settings WSL needs. Please wait...")
            set_busy(True)
            st["t0"] = 0

            def fix_job():
                q.put(("wslfix",) + enable_wsl_requirements())
            threading.Thread(target=fix_job, daemon=True).start()
        else:
            messagebox.showinfo("WSL cannot start", "If it still fails after this, check that Virtualization "
                                "(Intel VT-x / AMD SVM) is on in the PC's BIOS/UEFI settings.")

    def start(pipe):
        if st["busy"]:
            return
        c = current_cfg()
        if pipe == "update":            # same as Build, but always fetches the latest from GitHub
            c["offline"] = False
            pipe = "auto"
        games = run_games(c)
        if c.get("autofind"):
            for g in games:
                if not c[g]:
                    f = find_nds(g)
                    if f:
                        vars_[g].set(os.path.normpath(f) if IS_WIN else f)
                        c[g] = vars_[g].get()
        if not games:
            messagebox.showwarning("Which game?", "Choose at least one game, or tick Black 2 sprites.")
            return
        for g in games:
            rok, rmsg = project_report(c[GAMES[g]["repo"]], g)
            if rok is False:
                toggle("adv", True)
                messagebox.showwarning("Project folder", "The %s project folder is not right.\n\n%s" % (GAMES[g]["name"], rmsg))
                return
        if pipe in ("auto", "full"):
            for path, game, followers in chosen_roms(c):
                if not path:
                    messagebox.showwarning("Game file", "Choose your %s %s file first." % (GAMES[game]["name"], ROM_EXT.get(game, ".nds")))
                    return
                ok, text = rom_cache.get((path, game, followers)) or rom_report(path, game, for_followers=followers)
                if ok is False:
                    messagebox.showwarning("%s file" % GAMES[game]["name"], text)
                    return
        if pipe in ("auto", "full", "quick") and c["sd"]:
            ok, text = sd_report(c["sd"])
            if ok is False:
                if not os.path.isdir(c["sd"]) or os.path.basename(os.path.normpath(c["sd"])).lower() in ("3ds", "nintendo 3ds"):
                    messagebox.showwarning("SD card", text + "\n\nChoose the top of the card or clear the SD card field to save to your PC.")
                    return
                if not messagebox.askyesno("SD card", text + "\n\nCopy the game there anyway?"):
                    return
        if pipe in ("auto", "full"):
            warn = preflight_problems(c["out"], c.get("offline"))
            if warn and not messagebox.askyesno("Before we start", "\n\n".join(warn) + "\n\nContinue anyway?"):
                return
        # A first run may restart Windows before any build steps run.
        save_settings(dict(c, offline=offline.get()))
        w = wsl_state()
        if w == "no-virt":
            wsl_virt_help()
            return
        if w == "ok":
            wsl_set_done()
        tries = wsl_tries()
        if w != "ok" and tries >= 3:
            # Ran several times and WSL still is not ready: stop installing, show what Windows really says.
            messagebox.showwarning("WSL is not ready", "The WSL installer already ran on this PC %s times, so the builder "
                                   "will not run it again.\n\nWindows says:\n" % (tries if tries < 99 else "several") +
                                   (wsl_probe_text()[:300] or "(nothing)") +
                                   "\n\nTry, in this order:\n"
                                   "1. Restart the PC once.\n"
                                   "2. Open **Ubuntu** (or Ubuntu 24.04) from the Start menu once. If it asks for a user name and password, "
                                   "type anything, then close it.\n"
                                   "3. Press Build again.\n\n"
                                   "Still stuck? Troubleshooting > Check setup shows a plain report. To run the installer yourself: "
                                   "PowerShell (admin) > wsl --update, then wsl --install -d Ubuntu, then restart")
            return
        if w != "ok" and tries >= 1 and not restarted_since_install():
            messagebox.showinfo("Restart the computer", "The first part of the WSL setup is done, but Windows needs a restart "
                                "before the next part.\n\nRestart the PC, open this builder, and press Build again. "
                                "(The builder will not ask to install again until you have restarted.)")
            return
        if w != "ok":
            what = ("Windows needs a small free add-on called WSL, which lets this builder compile the game. "
                    "Your Windows has it set up only partly." if w == "no-distro" else
                    "Windows needs a small free add-on called WSL, which lets this builder compile the game. "
                    "It is not installed yet.")
            if tries >= 1:
                what = ("The PC has restarted, but Ubuntu is not installed yet. The second part of the setup downloads it "
                        "(a few hundred MB).")
            if messagebox.askyesno("One-time setup (about 10 minutes)", what + "\n\nThis happens once, never again:\n"
                                   "  1. Click Yes, then Yes again when Windows asks for permission.\n"
                                   "  2. Wait for the install window to finish, then restart the computer.\n"
                                   "  3. Open this builder again yourself. If a black window asks for a user name and "
                                   "password, type anything you will remember.\n"
                                   "  4. Press Build again. That is all. It is never asked again.\n\nInstall it now?"):
                status.set("Installing WSL + Ubuntu. Windows may show a black window for a few minutes. Please wait...")
                activity.set("Do not close this window. When the install finishes, a message here tells you to restart.")
                st["t0"] = 0
                set_busy(True)

                def wsl_job():
                    ok_, err_ = install_wsl()
                    if ok_:
                        wsl_tried()
                    q.put(("wsldone", ok_, (err_, wsl_state() if ok_ else "")))
                threading.Thread(target=wsl_job, daemon=True).start()
            return
        if pipe == "full" and not messagebox.askokcancel("Rebuild everything", "This rebuilds the whole game from scratch and "
                                                         "takes a long time. Continue?"):
            return
        if pipe == "cleantree":
            names = ", ".join(GAMES[g]["name"] for g in games)
            if not messagebox.askokcancel("Reset build cache?",
                                          "Clear temporary build files for %s? The next build will take longer." % names):
                return
        st.update(cancel=False, hint="", failed="", installed=[], project={}, cia=c["cia"], out=c["out"],
                  head={}, remote={}, cfg=c)
        hide_banner()
        log.configure(state="normal")
        log.delete("1.0", "end")
        log.configure(state="disabled")
        set_target(0, True)
        bar_color(ACCENT)
        pct_var.set("")
        st["t0"], st["last"], st["cur"] = time.time(), "", ""
        set_busy(True)
        status.set("Starting...")
        activity.set("")
        threading.Thread(target=worker, args=(pipe, c), daemon=True).start()

    def finish(ok, pipe):
        set_busy(False)
        text = log.get("1.0", "end")
        try:
            os.makedirs(os.path.dirname(LAST_LOG), exist_ok=True)
            with open(LAST_LOG, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            pass
        outd = st["out"]
        if st["cancel"]:
            status.set("Cancelled.")
            bar_color("#8a8f96")
            pct_var.set("Cancelled at %d%%. Press the button to carry on." % int(anim["shown"]))
            show_banner(False, "Cancelled. Press the button again to carry on where it stopped.")
            return
        if not ok:
            status.set("Stopped.")
            bar_color(BAD)
            pct_var.set("Stopped at %d%%. Read the red box below, then press 'Copy details for help' to share it." % int(anim["shown"]))
            failed = st["failed"]
            msg = explain(text, st["hint"], failed)
            recovery = None
            if failed == "setup" and pipe != "install":
                recovery = ("Repair tools", "install")
            elif failed in ("build", "full", "link", "relink") and STALE_RE.search(text):
                recovery = ("Reset build cache…", "cleantree")
                msg += "\nIf this happens again, reset the build cache and retry."
            show_banner(False, msg, outd if failed == "deploy" else "", recovery=recovery)
            toggle("details", True)
            return
        set_target(100)
        bar_color(GOOD)
        pct_var.set("Done!  100%")
        status.set("Done.")
        if pipe in ("check", "test", "install", "clean", "cleantree"):
            msg = {"clean": "Clean up finished.", "check": "Setup checked. Anything marked MISSING is installed by Build.",
                   "test": "All your patches fit. Nothing was changed.",
                   "cleantree": "Build cache reset. Press Build to try again.",
                   "install": "Build tools installed."}[pipe]
            show_banner(True, msg)
            if pipe == "check":
                toggle("details", True)
        elif st["installed"] and sprites_only(st.get("cfg", {})):
            show_banner(True, "Black 2 sprites copied to your SD card. In the game: L+R+Y > BATTLE > Black 2 sprites.", outd)
        elif st["installed"]:
            names = " and ".join("%s 3DS" % GAMES[g]["name"] for g, _ in st["installed"] if g)
            more = " To use the HOME Menu version instead, install the .cia from the cias folder on the card with FBI." if st["cia"] else ""
            show_banner(True, "Installed to your SD card. On your New 3DS, open Homebrew Launcher and start %s.%s" %
                        (names, more), outd)
        else:
            show_banner(True, "Saved to %s. Open the output folder for the game files and instructions." % outd, outd)

    def tick():
        """Once a second while busy: creep the bar inside the current step and show elapsed time + last output line."""
        if st["busy"] and st["t0"]:
            el = int(time.time() - st["t0"])
            cur = st["cur"]
            frac = 0.0
            if cur and cur not in ("needs", "get"):
                frac = min(0.9, (time.time() - st["t_step"]) / STEP_SECS.get(cur, 60)) * STEP_WEIGHT.get(cur, 2)
                set_target(100.0 * min(st["done_w"] + frac, st["plan_w"]) / max(st["plan_w"], 1))
            last = st["last"][:90]
            activity.set("Working for %d:%02d. Still going, safe to leave it.%s" %
                         (el // 60, el % 60, ("  Latest: " + last) if last else ""))
        root.after(1000, tick)

    def pump():
        try:
            while True:
                kind, a, b = q.get_nowait()
                if kind == "log":
                    emit(a, b)
                elif kind == "step":
                    st["cur"], st["t_step"] = a, time.time()
                    st["step_name"] = FRIENDLY.get(a, "")
                    n = max(st["planned"], 1)
                    if a not in ("needs", "get"):
                        status.set("Step %d of %d: %s..." % (min(st["done_steps"] + 1, n), n, FRIENDLY.get(a, a)))
                    else:
                        status.set(FRIENDLY.get(a, a) + "...")
                elif kind == "stepdone":
                    if a not in ("needs", "get"):
                        st["done_steps"] += 1
                        st["done_w"] += STEP_WEIGHT.get(a, 2)
                    st["cur"] = ""
                    set_target(100.0 * min(st["done_w"], st["plan_w"]) / max(st["plan_w"], 1))
                elif kind == "wsldone":
                    set_busy(False)
                    activity.set("")
                    if a and b[1] == "ok":
                        show_banner(True, "WSL and Ubuntu are ready. Press Build to continue.")
                    elif a and b[1] == "no-virt":
                        status.set("")
                        wsl_virt_help()
                    elif a:
                        status.set("Restart the computer now.")
                        messagebox.showinfo("One-time setup", "The installer finished. Now restart the computer.\n\n"
                                            "Then open this builder yourself and press Build. Nothing starts by itself at boot.")
                    else:
                        status.set("")
                        messagebox.showerror("One-time setup", "The installer did not finish: %s\n\nYou can do it by hand: open "
                                             "PowerShell as administrator (right-click Start), run:\n    wsl --update\n    wsl --install -d Ubuntu\n"
                                             "then restart the computer and open this builder again." % b[0])
                elif kind == "wslfix":
                    set_busy(False)
                    if a:
                        status.set("Restart the computer, then open this builder again.")
                        messagebox.showinfo("WSL settings", "Done. Restart the computer now, then open this builder and press "
                                            "Build. If WSL still will not start after that, turn on Virtualization "
                                            "(Intel VT-x / AMD SVM) in the PC's BIOS/UEFI settings.")
                    else:
                        status.set("")
                        messagebox.showerror("WSL settings", "Could not turn them on: %s\n\nBy hand, in PowerShell as administrator:\n"
                                             "  dism /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart\n"
                                             "  bcdedit /set hypervisorlaunchtype auto\nthen restart." % b)
                elif kind == "askclean":
                    if not a:
                        messagebox.showinfo("Clean up", "Nothing to clean up. Your saves, save backups, game files and the build cache are always kept.")
                        b.put(False)
                    else:
                        shown_items = "\n".join(a[:25]) + ("\n... and %d more" % (len(a) - 25) if len(a) > 25 else "")
                        b.put(messagebox.askyesno("Clean up old builds", "These old files will be removed:\n\n" + shown_items +
                                                  "\n\nSaves, save backups, your game files, settings and the build cache are never removed. Remove them?"))
                elif kind == "newer":
                    st["update"] = a
                    can_install = IS_WIN and getattr(sys, "frozen", False) and update_asset(a)
                    update_btn.configure(text="Update and restart" if can_install else "Get latest version",
                                         command=lambda release=a: start_update(release))
                    if not st["busy"]:
                        update_btn.pack(side="right")
                elif kind == "update_error":
                    update_failed(a)
                elif kind == "update_ready":
                    save_settings(current_cfg())
                    try:
                        launch_update(a, sys.executable)
                    except OSError as exc:
                        a.unlink(missing_ok=True)
                        update_failed(str(exc))
                    else:
                        root.destroy()
                        return
                elif kind == "project":
                    vars_[GAMES[a]["repo"]].set(b)
                elif kind == "recheck":
                    rom_pending.discard(a)
                    rom_cache[a] = b
                    check_rom(a[1])
                    update_build_button()
                elif kind == "done":
                    finish(a, b)
        except queue.Empty:
            pass
        root.after(100, pump)

    def on_close():
        if st.get("updating"):
            return
        if st["busy"]:
            if not messagebox.askyesno("Still building", "A build is running. Stop it and close?"):
                return
            cancel()
        save_settings(current_cfg())
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", on_close)

    if IS_WIN:      # older versions registered a resume-at-boot entry: remove any leftovers, silently
        threading.Thread(target=clean_boot_entries, daemon=True).start()
    refresh()
    if autofind.get() and any(var.get() and not vars_[game].get() for game, var in wants):
        root.after(0, do_autofind)
    pump()
    tick()
    animate()
    root.mainloop()


if __name__ == "__main__":
    run_gui()
