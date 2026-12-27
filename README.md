<p align="center">
  <img src="assets/banner.svg" alt="Pokémon 3DS Builder" width="900">
</p>

<h1 align="center">Pokémon 3DS Builder</h1>

<p align="center">
  One window that builds Pokémon Platinum, SoulSilver, HeartGold, Pinball, Black 2, or White 2 from your own cartridge dump, for a New Nintendo 3DS.
</p>

<p align="center">
  <a href="https://github.com/unowncollectables/patch-builder/releases/latest"><img alt="Release v1.6.3" src="https://img.shields.io/badge/release-v1.6.3-8f3129?style=flat-square"></a>
  &nbsp;
  <a href="#quick-start"><img alt="Windows 10/11 and WSL2" src="https://img.shields.io/badge/Windows_10%2F11_%2B_WSL2-1e345b?style=flat-square"></a>
  &nbsp;
  <a href="LICENSE"><img alt="License: GPL v3" src="https://img.shields.io/badge/license_GPL_v3-4e679c?style=flat-square"></a>
  &nbsp;
  <a href="https://discord.gg/VbCzqKkJcU"><img alt="Discord: Unown Collectables" src="https://img.shields.io/badge/Discord-Unown_Collectables-5865f2?style=flat-square"></a>
</p>

<p align="center">
  <a href="https://github.com/unowncollectables/patch-builder/releases/latest/download/Pokemon3DSBuilder.exe"><strong>Download for Windows</strong></a>
  &nbsp;·&nbsp;
  <a href="#quick-start"><strong>Quick start</strong></a>
  &nbsp;·&nbsp;
  <a href="#games"><strong>Games</strong></a>
  &nbsp;·&nbsp;
  <a href="#optional-add-ons"><strong>Add-ons</strong></a>
  &nbsp;·&nbsp;
  <a href="#sd-card-layout"><strong>SD card</strong></a>
  &nbsp;·&nbsp;
  <a href="#troubleshooting"><strong>Troubleshooting</strong></a>
  &nbsp;·&nbsp;
  <a href="https://discord.gg/VbCzqKkJcU"><strong>Discord</strong></a>
</p>

<p align="center">
  <sub>Bring your own game. This repository has no ROM, no save, and no game installer. The Windows app is <a href="https://github.com/unowncollectables/patch-builder/releases/latest">Pokemon3DSBuilder.exe</a>.</sub>
</p>

## Contents

<table>
  <tr>
    <td width="33%"><a href="#the-window">The window</a></td>
    <td width="33%"><a href="#games">Games</a></td>
    <td width="33%"><a href="#quick-start">Quick start</a></td>
  </tr>
  <tr>
    <td><a href="#optional-add-ons">Optional add-ons</a></td>
    <td><a href="#updates">Updates</a></td>
    <td><a href="#sd-card-layout">SD card layout</a></td>
  </tr>
  <tr>
    <td><a href="#advanced">Advanced</a></td>
    <td><a href="#troubleshooting">Troubleshooting</a></td>
    <td><a href="#the-ports">The ports</a> · <a href="#credits">Credits</a></td>
  </tr>
</table>

---

## The window

<p align="center">
  <sub>v1.6.3, captured from the current source with no game files chosen.</sub>
</p>

<p align="center">
  <img src="assets/builder-main.png" width="720" alt="Pokémon 3DS Builder v1.6.3 on the Build page: an empty game list, HOME Menu installer on, Use less memory off, Black 2 sprites off, and an empty SD card field">
</p>

<p align="center">
  <sub>Build. Add your dumps, pick an SD card if you want one, then press the red button.</sub>
</p>

<p align="center">
  <img src="assets/builder-advanced.png" width="720" alt="Advanced page of Pokémon 3DS Builder v1.6.3 with manual game ticks, the follower sprite pack field, an output folder, and empty project folders">
</p>

<p align="center">
  <sub>Advanced. Followers, the fan sprite pack, Offline, and project folders live here. The output folder in the picture is an empty stand-in. On Windows the default is Documents → Pokemon 3DS Builds.</sub>
</p>

The sidebar is **Build**, **Build log**, **Troubleshooting**, and **Advanced**. The line under the sidebar is the rule the button follows: it builds the latest version of each selected game from GitHub.

## Games

Every game here is for a **New Nintendo 3DS, New Nintendo 3DS XL, or New Nintendo 2DS XL** with custom firmware. An original 3DS or 2DS will not run these builds. You supply a dump of a cartridge you own. The builder checks the file before it compiles.

| Game | Dump the builder accepts | What you get |
| --- | --- | --- |
| **Platinum** | US Rev 1 `.nds`, untrimmed (128 MB), clean dump. Game code `CPUE`. | `3ds/platinum3ds/`. Optional following Pokémon if you also give it a US SoulSilver dump. |
| **SoulSilver** | US `.nds`, the clean dump. Game code `IPGE`. | `3ds/soulsilver3ds/`. |
| **HeartGold** | US `.nds`. Game code `IPKE`: the exact dump, or one whose data files and overlays all match it. | Experimental. Its own folder, HOME Menu title, and save, so it can sit beside SoulSilver. |
| **Pinball: Ruby &amp; Sapphire** | US `.gba`. Game code `BPPE`, the clean dump. | Experimental. The whole game is inside the `.3dsx` and `.cia`. No ROM is copied to the card. |
| **Black 2** | US `.nds`. Game code `IREO`, the clean dump. | Early port. Shares one project with White 2. `nitrofs/` and `overlays/` on the card. The `.nds` is not copied. |
| **White 2** | US `.nds`. Game code `IRDO`, the clean dump. | Same project as Black 2, its own card folder. |

The SHA1 the window requires, when a byte-for-byte dump is the rule:

| Game | SHA1 |
| --- | --- |
| Platinum | `0862ec35b24de5c7e2dcb88c9eea0873110d755c` |
| SoulSilver | `f8dc38ea20c17541a43b58c5e6d18c1732c7e582` |
| HeartGold | `4fcded0e2713dc03929845de631d0932ea2b5a37`, or data-and-overlay SHA1 `8b84c6b2d8f980f8c6247cc6814e7557f927dced` |
| Pinball | `9fec81ce2c5df589e0371a0bf2f92a5fe8db730b` |
| Black 2 | `e51e6dfb8678a3d19dcd2a10691b96a569ca0abb` |
| White 2 | `b5d7490be7b415b8f1e672a53e978a9cc667e56a` |

> [!NOTE]
> HeartGold is experimental. It is built from the SoulSilver project in a clone of its own, with its own output folder, HOME Menu title, and save.

> [!NOTE]
> Pokémon Pinball: Ruby &amp; Sapphire is experimental too. Pick the US `.gba` the same way you pick a `.nds`. The project rebuilds the game from your dump and requires the result to match it. Setup installs `libpng`, which that build needs.

> [!NOTE]
> Black 2 and White 2 are an early port and share one project folder. Tick either or both. The builder extracts `nitrofs` and `overlays` (including `arm9_ovt.bin`) and a `rom_header.bin`. It does not copy your `.nds`, and it does not create a save. An existing save is still backed up. The note written next to the build still says this copy reaches the title screen, with PRESS START text and the 3D Kyurem unfinished, and that it will not run on an original 3DS. If a download says the project is private, sign into GitHub inside WSL with `gh auth login`, or pick a clone you already have under **Advanced**.

## Quick start

| You need | |
| --- | --- |
| PC | Windows 10 version 2004 or later, or Windows 11, with internet. About 10 GB free for a first build. A later SoulSilver memory workaround can also want free disk for its swap file. |
| Console | New Nintendo 3DS, New 3DS XL, or New 2DS XL with custom firmware. See the [3DS Hacks Guide](https://3ds.hacks.guide/). |
| Game | Your own dump from the table above. It stays on your computer. |

1. Download [Pokemon3DSBuilder.exe](https://github.com/unowncollectables/patch-builder/releases/latest/download/Pokemon3DSBuilder.exe) and open it. If Windows SmartScreen says it protected your PC, choose **More info**, then **Run anyway**. The file on the release is the builder. It is not a signed Microsoft app.
2. Click **+ Add game files** and pick your dump. You can select more than one game. A line under each file says whether the builder accepts it.
3. To copy the finished game to the 3DS SD card, insert the card and click **Find**. The card is the drive that has a `Nintendo 3DS` folder. Pick the top of that card, not the `Nintendo 3DS` or `3ds` folder inside it. If more than one card shows up, use **Browse**. Leave the SD card field empty to save the build on the PC.
4. **HOME Menu installer** starts on. That also makes a `.cia` you can install with FBI. **Use less memory** is for a PC that runs out of RAM. **Black 2 sprites for SoulSilver / HeartGold** is optional and off until you turn it on.
5. Press the red button. With a card chosen it reads **Build and install to SD**. With the card field empty it reads **Build and save to PC**. The first run can ask to install WSL and Ubuntu. Say yes, approve the Windows permission box, wait for the install window, then restart if asked. Open the builder yourself afterwards. If a window asks for a Linux username and password, finish that first, then press Build again. Nothing is set to start at boot.
6. On the console, open the game in **Homebrew Launcher**. For the HOME Menu version, open **FBI** and install the game’s `.cia` from the card’s `cias` folder.

The first build can take an hour or more. The builder downloads the game project and the devkitPro tools for you. Later builds are quicker. Finished files also go to **Documents → Pokemon 3DS Builds** unless you set another folder under **Advanced**. After a build, **Open output folder** opens that folder. It holds the game files and a short “how to put this on your 3DS” note.

**v1.6.3 WSL setup.** The one-time installer runs `wsl --update`, then `wsl --install -d Ubuntu-24.04`. Ubuntu 24.04 is preferred because the animated HOME Menu banner wants Python 3.12. If that name is unknown (`Invalid distribution name: 'Ubuntu-24.04'` on older Windows or older WSL), the same step falls back to `wsl --install -d Ubuntu`. You do not have to type those commands unless the installer’s own window fails. If it does, the steps are under [Troubleshooting](#troubleshooting).

## Optional add-ons

Nothing in this list is shipped with the builder or with the game projects. You bring the extra dump or the sprite pack the same way you bring the game.

### Following Pokémon on Platinum

Select Platinum, then **Advanced → Add SoulSilver for Platinum followers…** and choose a US SoulSilver `.nds`. Building Platinum and SoulSilver in one run does the same job. The builder writes `followers.bin` beside the Platinum `.3dsx`. A US SoulSilver file is enough for followers. Building SoulSilver itself still needs the exact dump in the table above.

### Animated Black 2 battle sprites

**Options → Black 2 sprites for SoulSilver / HeartGold** makes `b2sprites.bin` from your own US Black 2 `.nds`. A US White 2 file is used when that is the one you picked. The first run of just the sprites is about five minutes.

- Turn on **only** that switch, with no game ticked, to make the sprites and skip the game build.
- The file is copied to `3ds/soulsilver3ds/` and, when that folder is already on the card, to `3ds/heartgold3ds/`.
- In SoulSilver or HeartGold, open Settings with <kbd>L</kbd> + <kbd>R</kbd> + <kbd>Y</kbd>, then **BATTLE → Black 2 sprites**. The sprites stay off until you turn that row on.
- Platinum can use the same pack. Its port reads `3ds/platinum3ds/b2sprites.bin` and, when that file is absent, `3ds/soulsilver3ds/b2sprites.bin`. In Platinum the row is under **Look**.

The sprite pack is made on your PC from your dump. This repository does not contain Black 2’s art.

### Fan follower sprites on Black 2 / White 2

Most Pokémon already walk with the games’ own overworld sprites. 103 species have no walking sprite in Black 2 / White 2. For those, you can supply the [fan-made overworld sprite pack](https://www.pokecommunity.com/threads/all-overworld-pokemon-shinys-and-forms-included-up-to-black-and-white.330824/) (a `.rar` or a `.zip`) under **Advanced → Follower sprite pack for Black 2 / White 2**.

The converter in `fan_sprites.py` opens only an allowlist:

- The 103 species that have no walking sprite in the game.
- Extra forms drawn by the same two artists: Deerling and Sawsbuck seasons, Meloetta Pirouette, and the Genesect drives.
- Base sprites from Unova Overworlds by CSc-A7X / csandoval / myumorph (“Use them freely, we made it for all of you, just give proper credit!!!”).
- The shiny set by 2and2makes5, under those same terms.
- The pack compilation by MissingLukey. `FOLLOWER_CREDITS.txt`, written next to the sprites, names these artists and the pack’s other credited contributors.

Left out on purpose, because the converter never opens those sheets:

- Generation I–IV sheets. Those are rips from Nintendo’s games.
- Every species outside the 103.
- Zyon17’s Black Kyurem and White Kyurem forms, and the shiny versions of those two forms. Zyon17’s terms require asking permission first, and that permission cannot be obtained, so those forms stay on the port’s own battle-sprite fallback.

If an allowlisted sheet is missing, the conversion fails and writes nothing. Without a pack, those 103 species use the port’s battle-sprite conversion, and a build with the pack field empty removes a previous `followers_fan.bin` and `FOLLOWER_CREDITS.txt` so the output matches a build that never had a pack. Both files are copied to the game’s SD folder only when you supplied a pack. The pack itself is never part of this repository.

## Updates

From **v1.3.17** on, the Windows app checks GitHub when it opens. When a newer release exists, the button reads **Update and restart**. Click it when you are finished building. The app checks the download, replaces the executable, and reopens with your saved settings. If you are running from source, or the in-app install cannot run, the button reads **Get latest version** and opens the [releases page](https://github.com/unowncollectables/patch-builder/releases/latest).

On **v1.3.16 or older**, or when the in-app update fails, close the builder and replace your copy with the [latest executable](https://github.com/unowncollectables/patch-builder/releases/latest/download/Pokemon3DSBuilder.exe).

**Build** also checks the game projects and fast-forwards a clean clone to the latest `main`. **Advanced → Offline: skip game updates during a normal build** skips that check. **Advanced → Update and build** checks GitHub even while Offline is selected. If new game code is pushed during a build, the builder updates and does a short rebuild, up to twice, so the copy you just made is still current.

## SD card layout

<details>
<summary><strong>Folders, filenames, and save backups</strong></summary>

The builder backs up an existing save into that game’s `save_backups/` folder before it copies a new build. It never overwrites or deletes a save. **Troubleshooting → Delete old builds…** lists what it would remove and waits for a yes. Saves, save backups, your game files, settings, and the build cache are kept.

| Game | SD folder | Program | What else lands on the card | Save |
| --- | --- | --- | --- | --- |
| Platinum | `3ds/platinum3ds/` | `platinum3ds_full.3dsx` | `platinum.nds`, and `followers.bin` when you built followers | `platinum.sav` |
| SoulSilver | `3ds/soulsilver3ds/` | `soulsilver3ds.3dsx` | `soulsilver.nds`, and `b2sprites.bin` when you built Black 2 sprites | `soulsilver.sav` |
| HeartGold | `3ds/heartgold3ds/` | `heartgold3ds.3dsx` | `heartgold.nds`, and `b2sprites.bin` when that folder is already there | `heartgold.sav` |
| Pinball | `3ds/pinball-rs/` | `pinball-rs.3dsx` | No ROM. `log.txt` and `crash.txt` are written by the game when it runs | `pinball.sav` |
| Black 2 | `3ds/black2_3ds/` | `black2_3ds.3dsx` | `nitrofs/`, `overlays/`, `rom_header.bin`. Optional `followers_fan.bin` and `FOLLOWER_CREDITS.txt` | Existing `black2.sav` is backed up. A new save is not created |
| White 2 | `3ds/white2_3ds/` | `white2_3ds.3dsx` | Same layout as Black 2 | Existing `white2.sav` is backed up. A new save is not created |

`.cia` files go in `cias/` at the top of the card: `platinum3ds.cia`, `soulsilver3ds.cia`, `heartgold3ds.cia`, `pinball-rs.cia`, `black2_3ds.cia`, `white2_3ds.cia`. Install them with FBI. A previous `.3dsx` is kept once, as a `.prev` file, when a new one is copied.

Copying by hand uses the same names. Open the game’s output folder and copy its `.3dsx` (and, for Black 2 / White 2, `nitrofs/` and `overlays/`) into the folder above. Copy your dump only for Platinum, SoulSilver, and HeartGold, and only under the filename in the table. If that file is already on the card, leave it.

</details>

## Advanced

<details>
<summary><strong>Options most people never need</strong></summary>

- **Manual game selection** ticks Platinum, SoulSilver, HeartGold, Pinball, Black 2, and White 2 without using **Add game files**. **Look for files in Downloads, Desktop and Documents** fills an empty box when a matching dump is sitting in one of those folders.
- **Add SoulSilver for Platinum followers…** is on when Platinum is selected and SoulSilver is not.
- **Follower sprite pack** is the Black 2 / White 2 fan pack described above.
- **Output folder** is where finished builds are saved. The default is Documents → Pokemon 3DS Builds.
- **Offline** skips game-project updates on a normal build.
- **Also apply the older Platinum patches/\*.patch** is the legacy Platinum patch set.
- **Clean up boot entries** (Windows only) removes a startup entry an older builder may have left. Current builds do not register one, and they clear a leftover on their own.
- **Project folders** can stay empty. The builder then downloads into your Linux or WSL home: `3ds-platinum`, `Pokemon-Soulsilver-New3ds`, `Pokemon-HeartGold-New3ds` (its own copy of the SoulSilver project), `Pokemon-Pinball-New3ds`, and `Pokemon-Black2-White2-New3ds` (one folder for both games). Point a box at a folder you already cloned if you have one.
- **Update and build**, **Quick rebuild**, **Full build…**, and **Test Platinum patches** are the other ways to build. Quick rebuild relinks after a small local edit. Full build runs the long steps again. Test Platinum patches checks that local patches still apply and changes nothing.

</details>

<details>
<summary><strong>Run from source or the command line</strong></summary>

On Windows, install Python 3 with **Add Python to PATH** selected. Run `python p3ds_builder.py`, or run `build_exe.bat` to package `Pokemon3DSBuilder.exe`. On Linux, install `python3-tk` and run `python3 p3ds_builder.py`.

Download a game project and run its build script. Replace the example paths with your own.

```sh
bash p3ds_get.sh platinum
P3DS_ROOT=~/3ds-platinum P3DS_PLATINUM=~/platinum.nds P3DS_OUT=~/3ds-builds P3DS_CIA=1 bash p3ds_build.sh all

bash p3ds_get.sh soulsilver
P3DS_ROOT=~/Pokemon-Soulsilver-New3ds P3DS_SOULSILVER=~/soulsilver.nds P3DS_OUT=~/3ds-builds P3DS_CIA=1 bash ss_build.sh all

bash p3ds_get.sh heartgold
P3DS_ROOT=~/Pokemon-HeartGold-New3ds P3DS_HEARTGOLD=~/heartgold.nds P3DS_OUT=~/3ds-builds P3DS_CIA=1 bash hg_build.sh all

bash p3ds_get.sh pinball
P3DS_ROOT=~/Pokemon-Pinball-New3ds P3DS_PINBALL=~/pinball.gba P3DS_OUT=~/3ds-builds P3DS_CIA=1 bash pinball_build.sh all

bash p3ds_get.sh black2
P3DS_ROOT=~/Pokemon-Black2-White2-New3ds P3DS_B2W2_GAME=b2 P3DS_BLACK2=~/black2.nds P3DS_OUT=~/3ds-builds P3DS_CIA=1 bash b2w2_build.sh all

P3DS_ROOT=~/Pokemon-Black2-White2-New3ds P3DS_B2W2_GAME=w2 P3DS_WHITE2=~/white2.nds P3DS_OUT=~/3ds-builds P3DS_CIA=1 bash b2w2_build.sh all
```

On a fresh machine, run that game’s `setup` step with administrator rights. For Platinum: `sudo env P3DS_ROOT="$HOME/3ds-platinum" bash p3ds_build.sh setup`. Use `check` to inspect the setup, or `quick` to relink an existing build. Set `P3DS_SD` to copy straight to the card from Linux. Omit `P3DS_CIA` to skip the HOME Menu installer.

A fan pack on the command line is `P3DS_FAN_PACK` pointing at your `.zip` or `.rar`. Black 2 sprites on a SoulSilver or HeartGold build are `P3DS_B2SPRITES=1` plus `P3DS_BLACK2` or `P3DS_WHITE2`.

Maintainers ship a release by updating `VERSION` in `p3ds_builder.py` and pushing a `v*` tag. GitHub Actions builds the executable and attaches it to the release.

</details>

<details>
<summary><strong>Work with Platinum patches</strong></summary>

| Path in the Platinum project | Patch format |
| --- | --- |
| `work_patches/overlays/<folder>__<file>.c.patch` | Game source. Use flattened names such as `overlay005__fieldmap.c` in the file and diff headers. |
| `work_patches/overlays/include_<name>.patch` | Git-style header patch against `native-probe/pokeplatinum`, with paths such as `a/include/...`. |
| `work_patches/native/<anything>.patch` | Git-style patch to pspoke `port/` code, with paths such as `a/native-audio-app/platform.c`. |
| `pspoke-patches/NNNN-*.patch` | A commit made with `git format-patch`. Changes trigger a full build. |

The builder dry-runs every patch before it applies any of them. New patches are applied, edited patches replace their previous version, deleted patches are reversed, and unchanged patches are skipped. **Advanced → Test Platinum patches** checks them before a build.

See [AGENTS.md](AGENTS.md) for repository conventions.

</details>

## Troubleshooting

If a build fails, start with **Troubleshooting → Check setup**.

<details>
<summary><strong>Common fixes</strong></summary>

<p align="center">
  <img src="assets/builder-troubleshooting.png" width="640" alt="Fix-it tools: Check setup, Repair tools, Reset build cache, and Delete old builds">
</p>

- **Windows SmartScreen.** “Windows protected your PC” on a fresh download: **More info**, then **Run anyway**. Download the exe from this repository’s [latest release](https://github.com/unowncollectables/patch-builder/releases/latest) so you have the file the release page published.
- **The compiler runs out of memory.** Turn on **Use less memory** under **Options** (slower, and safer on a PC with little RAM), then press Build again.
- **SoulSilver stops around 50% with `cc1: Killed`.** Windows is giving Linux (WSL) too little memory for one very large file, and **Use less memory** cannot fix that one. Press Win+R, type `%UserProfile%`, and create a file named `.wslconfig` there (no `.txt`) containing:

  ```
  [wsl2]
  memory=12GB
  swap=16GB
  ```

  Then open PowerShell, run `wsl --shutdown`, and press Build again. If the PC has 8 GB of RAM or less, use `memory=6GB` and `swap=20GB` (slower, and it needs free disk space for the swap file).
- **Build tools fail to install.** Open **Troubleshooting → Check setup**, or choose **Repair tools**. The builder downloads its devkitPro tools and checks them.
- **Windows cannot start WSL.** Follow the one-time setup prompts. If the builder says virtualization is off, turn on Intel VT-x or AMD SVM in the PC’s BIOS or UEFI and restart. When WSL is installed but still will not start, Build can turn on Virtual Machine Platform and Windows’ own hypervisor. That change can be reversed, and an older VirtualBox or VMware may need an update afterwards.
- **WSL setup fails with `Invalid distribution name: 'Ubuntu-24.04'`.** The WSL on that PC is too old to know that name. v1.6.3 already runs `wsl --update` and then falls back to plain Ubuntu. If you are doing it by hand, open PowerShell as administrator and run `wsl --update`, then `wsl --install -d Ubuntu`, then restart and press Build again.
- **Setup says `Cannot open: Function not implemented`.** Ubuntu is running as WSL 1. Open PowerShell and run `wsl --update`, then `wsl --set-version Ubuntu 2` (run Windows Update first if that fails), then press Build again.
- **The game file is rejected.** Read the line under the file. Use a clean US dump of the game you selected. Platinum has to be untrimmed Rev 1.
- **The SD card is missing or write-protected.** Reinsert it and check the lock switch. You can clear the SD card field and save the build on the PC.
- **The same step keeps failing.** **Troubleshooting → Reset build cache…** clears temporary build files. The next build takes longer. Your save is not part of that cache.
- **Old builds are filling the disk.** **Troubleshooting → Delete old builds…** shows the list first. Saves, save backups, your dumps, settings, and the build cache stay.
- **You still need help.** Click **Copy details for help** and paste the log into an issue, or bring it to [Discord](https://discord.gg/VbCzqKkJcU). Include the builder version (it is on the red bar) and the game you were building. Share the log only: no ROM, no save, no BIOS, no keys. The same text is saved as `p3ds_builder_last_log.txt` in your output folder. [Open a GitHub issue](https://github.com/unowncollectables/patch-builder/issues).

</details>

## The ports

The builder is the front door. Each game is its own project, and the red button builds whatever `main` is there now.

| Port | Project |
| --- | --- |
| Platinum | [3ds-platinum](https://github.com/unowncollectables/3ds-platinum) |
| HeartGold and SoulSilver | [Pokemon-HeartGold-SoulSilver-New3ds](https://github.com/unowncollectables/Pokemon-HeartGold-SoulSilver-New3ds) |
| Black 2 and White 2 | [Pokemon-Black2-White2-New3ds](https://github.com/unowncollectables/Pokemon-Black2-White2-New3ds) |
| Pinball: Ruby &amp; Sapphire | [Pokemon-Pinball-New3ds](https://github.com/unowncollectables/Pokemon-Pinball-New3ds) |

Questions and bug reports also land in [Unown Collectables on Discord](https://discord.gg/VbCzqKkJcU). Paste logs as text. No ROMs, dumps, BIOS files, keys, or saves.

## Credits

- This builder is [GPL-3.0](LICENSE), by [unowncollectables](https://github.com/unowncollectables).
- The games it builds are separate GPL ports: Platinum on [pspoke](https://github.com/IbrahimIrfan/pspoke) and [pret/pokeplatinum](https://github.com/pret/pokeplatinum), HeartGold and SoulSilver on [pret/pokeheartgold](https://github.com/pret/pokeheartgold), Black 2 and White 2 on [pokebw2](https://github.com/fuddlesworth/pokebw2), Pinball on [pret/pokepinballrs](https://github.com/pret/pokepinballrs). Their own credits and third-party notices live in those repositories.
- Optional Black 2 / White 2 follower sprites, only when you supply the pack: Unova Overworlds by CSc-A7X / csandoval / myumorph, shiny set by 2and2makes5, pack compiled by MissingLukey. The generated `FOLLOWER_CREDITS.txt` is the full list. Zyon17’s Kyurem forms are not used.
- [devkitPro](https://devkitpro.org/) supplies the 3DS toolchain the setup step downloads.
- The window, the scripts, and this page are part of the same GPL-3.0 work. See [LICENSE](LICENSE).

## Legal

This unofficial, personal-use fan project is licensed under the [GNU GPL v3](LICENSE). You supply the original game by dumping your own cartridge. The repository contains the builder’s source and documentation only: no ROMs, game assets, saves, or prebuilt games. Pokémon is a trademark of Nintendo, Creatures, and GAME FREAK. This project is not affiliated with or endorsed by them.
