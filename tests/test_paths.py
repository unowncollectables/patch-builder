"""python3 -m unittest discover tests   (no GUI, no WSL needed)"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import p3ds_builder as b


class DrivePaths(unittest.TestCase):
    def test_drive_forms(self):
        for p in ("F:\\", "F:", "f:/", "F:/", " F:\\ ", '"F:\\"'):
            self.assertEqual(b.drive_to_mnt(p), "/mnt/f/", p)
        self.assertEqual(b.drive_to_mnt("E:\\SD card\\x"), "/mnt/e/SD card/x")
        self.assertIsNone(b.drive_to_mnt("/media/me/SD"))
        self.assertIsNone(b.drive_to_mnt("\\\\wsl$\\Ubuntu\\home"))

    def test_sd_not_given_to_wsl_on_windows(self):
        old = b.IS_WIN
        b.IS_WIN = True
        try:
            for p in ("F:\\", "F:", "f:/"):
                script = b.build_command({"repo": "/home/me/3ds-platinum", "sd": p}, False, ["deploy"])[-1]
                self.assertNotIn("P3DS_SD", script, p)      # the exe copies to the card itself (sd_copy)
        finally:
            b.IS_WIN = old


class BuilderUpdate(unittest.TestCase):
    def test_asset_requires_the_official_url_and_checksum(self):
        tag = "v1.3.99"
        url = b.RELEASES_PAGE.removesuffix("/latest") + "/download/" + tag + "/Pokemon3DSBuilder.exe"
        asset = {"browser_download_url": url, "digest": "sha256:" + "a" * 64, "size": 123, "state": "uploaded"}
        self.assertEqual(b.update_asset({"tag_name": tag, "assets": [asset]}), (url, "a" * 64, 123))
        for changed in ({"browser_download_url": "https://example.org/update.exe"}, {"digest": None}, {"size": 0}):
            self.assertIsNone(b.update_asset({"tag_name": tag, "assets": [dict(asset, **changed)]}))

    def test_update_rejects_a_bad_checksum_and_cleans_up(self):
        import hashlib
        import io
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Pokemon3DSBuilder.exe"
            exe.write_bytes(b"existing")
            url = "https://github.com/example/update.exe"
            with patch.object(b.urllib.request, "urlopen", return_value=io.BytesIO(b"bad")):
                with self.assertRaisesRegex(OSError, "checksum"):
                    b.stage_update((url, "0" * 64, 3), exe)
            self.assertEqual(list(Path(tmp).iterdir()), [exe])
            payload = b"verified"
            with patch.object(b.urllib.request, "urlopen", return_value=io.BytesIO(payload)):
                staged = b.stage_update((url, hashlib.sha256(payload).hexdigest(), len(payload)), exe)
            self.assertEqual(staged.parent, exe.parent)
            self.assertEqual(staged.read_bytes(), payload)
            self.assertEqual(exe.read_bytes(), b"existing")


class LowMemory(unittest.TestCase):
    def test_single_job_reaches_all_three_build_drivers_only_when_checked(self):
        for game, info in b.GAMES.items():
            with self.subTest(game=game):
                cfg = {info["repo"]: "/home/me/port", "low_memory": True}
                script = b.build_command(cfg, False, ["needs"], game=game)[-1]
                self.assertIn("export P3DS_JOBS=1 MAKEFLAGS=-j1", script)
                self.assertIn(info["script"], script)
                cfg["low_memory"] = False
                self.assertNotIn("P3DS_JOBS", b.build_command(cfg, False, ["needs"], game=game)[-1])

    def test_memory_failure_points_to_the_checkbox(self):
        msg = b.explain("gcc: fatal error: Killed signal terminated program cc1",
                        "A generic build error", "full")
        self.assertIn("Use less memory (slower)", msg)
        self.assertIn(".wslconfig", msg)


class HeartGoldReady(unittest.TestCase):
    def _rom(self, code):
        import tempfile
        f = os.path.join(tempfile.mkdtemp(), "x.nds")
        with open(f, "wb") as h:
            h.write(b"POKEMON HG".ljust(12, b"\0") + code + b"\0" * 0x200)
        return f

    def test_hg_file_recognised_and_kept_out_of_other_boxes(self):
        hg, ss = self._rom(b"IPKE"), self._rom(b"IPGE")
        self.assertFalse(b.rom_report(hg, "heartgold")[0])      # US HeartGold but not the exact dump: the build would stop
        old = b.HG_SHA1
        b.HG_SHA1 = b._sha1(hg)
        try:
            self.assertTrue(b.rom_report(hg, "heartgold")[0])
        finally:
            b.HG_SHA1 = old
        self.assertFalse(b.rom_report(ss, "heartgold")[0])
        self.assertIn("SoulSilver box", b.rom_report(ss, "heartgold")[1])
        self.assertFalse(b.rom_report(hg, "soulsilver")[0])
        self.assertIn("HeartGold box", b.rom_report(hg, "soulsilver")[1])
        self.assertFalse(b.rom_report(hg, "platinum")[0])

    def test_hg_is_a_separate_game(self):
        g, ss = b.GAMES["heartgold"], b.GAMES["soulsilver"]
        self.assertEqual(g["script"], "hg_build.sh")
        self.assertNotEqual(g["repo"], ss["repo"])                     # its own project folder setting
        self.assertFalse(set(g["folders"]) & set(ss["folders"]))       # and its own clone
        self.assertEqual(b.game_out_dir("/h/x", "soulsilver"), "/h/x/soulsilver3ds/full")
        self.assertEqual(b.game_out_dir("/h/y", "heartgold"), "/h/y/heartgold3ds/full")
        for a, c in zip(b.SD_LAYOUT["heartgold"], b.SD_LAYOUT["soulsilver"]):
            self.assertNotEqual(a, c)                                  # no SD folder, program, .cia, ROM or save name shared
        self.assertEqual(b.selected_games({"want_ss": True, "want_hg": True}), ["soulsilver", "heartgold"])
        script = b.build_command({"hgrepo": "/h/y", "ssrepo": "/h/x", "heartgold": "/r/hg.nds"}, False, ["check"], game="heartgold")[-1]
        self.assertIn("P3DS_ROOT='/h/y'", script.replace('"', "'"))
        self.assertIn("P3DS_HEARTGOLD", script)
        self.assertIn("hg_build.sh", script)

    def test_hg_copy_never_touches_soulsilver(self):
        import tempfile
        t = tempfile.mkdtemp()
        out, sd = os.path.join(t, "out"), os.path.join(t, "F")
        os.makedirs(os.path.join(out, "HeartGold")); os.makedirs(os.path.join(sd, "3ds", "soulsilver3ds"))
        open(os.path.join(out, "HeartGold", "heartgold3ds.3dsx"), "wb").write(b"hg")
        ssd = os.path.join(sd, "3ds", "soulsilver3ds")
        for n in ("soulsilver.sav", "soulsilver3ds.3dsx", "soulsilver.nds"):
            open(os.path.join(ssd, n), "wb").write(b"SS" + n.encode())
        before = {n: open(os.path.join(ssd, n), "rb").read() for n in os.listdir(ssd)}
        rom = os.path.join(t, "hg.nds"); open(rom, "wb").write(b"rom")
        ok, msg, d = b.sd_copy("heartgold", out, sd, rom, log=lambda *_: None)
        self.assertTrue(ok, msg)
        self.assertEqual(os.path.normpath(d), os.path.join(sd, "3ds", "heartgold3ds"))
        self.assertEqual(sorted(os.listdir(d)), ["heartgold.nds", "heartgold3ds.3dsx"])
        self.assertEqual({n: open(os.path.join(ssd, n), "rb").read() for n in os.listdir(ssd)}, before)


class GameSelection(unittest.TestCase):
    def test_identifies_game_by_header_even_with_unhelpful_names(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "backup.nds"
            for code, game in ((b"CPUE", "platinum"), (b"IPGJ", "soulsilver"),
                               (b"IPKE", "heartgold"), (b"IREO", "black2"),
                               (b"IRDO", "white2"), (b"ABCD", None), (b"IPK", None)):
                with self.subTest(code=code):
                    path.write_bytes(bytes(12) + code)
                    self.assertEqual(b.identify_game_file(path), game)

    def test_checks_soulsilver_as_optional_only_when_platinum_needs_it(self):
        cfg = {"platinum": "plat.nds", "soulsilver": "ss.nds", "heartgold": "hg.nds", "want_plat": True}
        self.assertEqual(b.chosen_roms(cfg), [("plat.nds", "platinum", False), ("ss.nds", "soulsilver", True)])
        cfg["want_ss"] = True
        self.assertEqual(b.chosen_roms(cfg), [("plat.nds", "platinum", False), ("ss.nds", "soulsilver", False)])
        cfg.update(want_plat=False, want_ss=False, want_hg=True)
        self.assertEqual(b.chosen_roms(cfg), [("hg.nds", "heartgold", False)])


class SoulSilverReady(unittest.TestCase):
    def test_build_requires_clean_dump_but_platinum_followers_accept_us_file(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as tmp:
            rom = Path(tmp) / "soulsilver.nds"
            rom.write_bytes(b"POKEMON SS".ljust(12, bytes(1)) + b"IPGE" + bytes(0x200))
            self.assertFalse(b.rom_report(rom, "soulsilver")[0])
            self.assertTrue(b.rom_report(rom, "soulsilver", for_followers=True)[0])
            with patch.object(b, "SS_SHA1", b._sha1(rom)):
                self.assertTrue(b.rom_report(rom, "soulsilver")[0])


class SdCopy(unittest.TestCase):
    def test_unchecked_cia_does_not_copy_old_installer(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            out, sd = Path(tmp) / "out", Path(tmp) / "sd"
            src = out / "SoulSilver"
            src.mkdir(parents=True)
            sd.mkdir()
            (src / "soulsilver3ds.3dsx").write_bytes(b"game")
            (src / "soulsilver3ds.cia").write_bytes(b"old installer")
            ok, msg, _ = b.sd_copy("soulsilver", out, sd, None, log=lambda _: None, include_cia=False)
            self.assertTrue(ok, msg)
            self.assertFalse((sd / "cias").exists())

    def test_failed_copy_keeps_the_previous_file(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        def fail_mid_copy(_src, dest):
            Path(dest).write_bytes(b"partial")
            raise OSError("card removed")

        with TemporaryDirectory() as tmp:
            src, dest = Path(tmp) / "source", Path(tmp) / "game.3dsx"
            src.write_bytes(b"new game")
            dest.write_bytes(b"previous game")
            with patch("shutil.copyfile", side_effect=fail_mid_copy), self.assertRaises(OSError):
                b._copy_to_card(src, dest, verify=True)
            self.assertEqual(dest.read_bytes(), b"previous game")
            self.assertEqual(set(Path(tmp).iterdir()), {src, dest})

    def test_copy_keeps_save_and_backs_it_up(self):
        import tempfile
        t = tempfile.mkdtemp()
        out, sd = os.path.join(t, "out"), os.path.join(t, "F")
        os.makedirs(os.path.join(out, "Platinum")); os.makedirs(os.path.join(sd, "3ds", "platinum3ds"))
        for n, data in (("platinum3ds_full.3dsx", b"new"), ("platinum3ds.cia", b"cia"), ("followers.bin", b"fb")):
            open(os.path.join(out, "Platinum", n), "wb").write(data)
        g = os.path.join(sd, "3ds", "platinum3ds")
        open(os.path.join(g, "platinum.sav"), "wb").write(b"SAVE")
        open(os.path.join(g, "platinum3ds_full.3dsx"), "wb").write(b"old")
        rom = os.path.join(t, "pt.nds"); open(rom, "wb").write(b"rom")
        ok, msg, d = b.sd_copy("platinum", out, sd, rom, log=lambda *_: None)
        self.assertTrue(ok, msg)
        self.assertEqual(open(os.path.join(g, "platinum.sav"), "rb").read(), b"SAVE")
        self.assertEqual(len(os.listdir(os.path.join(g, "save_backups"))), 1)
        self.assertEqual(open(os.path.join(g, "platinum3ds_full.3dsx"), "rb").read(), b"new")
        self.assertEqual(open(os.path.join(g, "platinum3ds_full.3dsx.prev"), "rb").read(), b"old")
        self.assertTrue(os.path.isfile(os.path.join(g, "platinum.nds")))
        self.assertTrue(os.path.isfile(os.path.join(g, "followers.bin")))
        self.assertTrue(os.path.isfile(os.path.join(sd, "cias", "platinum3ds.cia")))
        ok, msg, _ = b.sd_copy("platinum", out, os.path.join(t, "nope"), rom, log=lambda *_: None)
        self.assertFalse(ok)
        self.assertIn("not there", msg)


class OutputFolder(unittest.TestCase):
    def test_out_exported(self):
        old = b.IS_WIN
        b.IS_WIN = True
        try:
            cmd = b.build_command({"repo": "/home/me/3ds-platinum", "out": "C:\\Users\\me\\Documents\\Pokemon 3DS Builds"}, False, ["deploy"])
            self.assertIn("export P3DS_OUT='/mnt/c/Users/me/Documents/Pokemon 3DS Builds'", cmd[-1])
        finally:
            b.IS_WIN = old


class OutDirs(unittest.TestCase):
    def test_out_dir(self):
        self.assertEqual(b.game_out_dir("/home/monke/3ds-platinum", "platinum"), "/home/monke/3ds-platinum/platinum3ds/full")
        self.assertEqual(b.game_out_dir("/home/monke/3ds-platinum/", "platinum"), "/home/monke/3ds-platinum/platinum3ds/full")
        self.assertEqual(b.game_out_dir("/home/monke/Pokemon-Soulsilver-New3ds", "soulsilver"),
                         "/home/monke/Pokemon-Soulsilver-New3ds/soulsilver3ds/full")
        self.assertEqual(b.game_out_dir("C:\\Users\\me\\3ds-platinum\\", "platinum"), "C:\\Users\\me\\3ds-platinum\\platinum3ds\\full")
        self.assertEqual(b.game_out_dir("\\\\wsl.localhost\\Ubuntu\\home\\me\\3ds-platinum", "platinum"),
                         "\\\\wsl.localhost\\Ubuntu\\home\\me\\3ds-platinum\\platinum3ds\\full")


class Pinball(unittest.TestCase):
    @staticmethod
    def gba(code):
        return bytes(0xAC) + code + bytes(2) + b"\x96" + bytes(0x200)

    def test_gba_file_is_recognised_and_checked(self):
        import hashlib
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            rom = Path(tmp) / "dump.gba"
            rom.write_bytes(self.gba(b"BPPE"))
            self.assertEqual(b.identify_game_file(rom), "pinball")
            self.assertFalse(b.rom_report(str(rom), "pinball")[0])      # right game, not the exact dump
            old = b.PINBALL_SHA1
            b.PINBALL_SHA1 = hashlib.sha1(rom.read_bytes()).hexdigest()
            try:
                self.assertTrue(b.rom_report(str(rom), "pinball")[0])
            finally:
                b.PINBALL_SHA1 = old
            rom.write_bytes(self.gba(b"BPPJ"))
            self.assertIn("another region", b.rom_report(str(rom), "pinball")[1])
            rom.write_bytes(self.gba(b"AXVE"))
            self.assertIsNone(b.identify_game_file(rom))
            self.assertIn("not Pokemon Pinball", b.rom_report(str(rom), "pinball")[1])
            nds = Path(tmp) / "x.nds"
            nds.write_bytes(bytes(12) + b"CPUE" + bytes(0x200))
            self.assertIn("DS game", b.rom_report(str(nds), "pinball")[1])
            self.assertEqual(b.identify_game_file(nds), "platinum")

    def test_plan_and_command(self):
        self.assertEqual(b.selected_games({"want_pb": True}), ["pinball"])
        self.assertEqual(b.plan_for("pinball", "auto", {"cia": True}, ["setup", "full"]),
                         [(True, ["setup"]), (False, ["stage", "build", "cia", "deploy"])])
        self.assertEqual(b.plan_for("pinball", "quick", {}), [(False, ["build", "deploy"])])
        script = b.build_command({"pbrepo": "/h/p", "pinball": "/r/p.gba", "soulsilver": "/r/ss.nds"}, False, ["check"], game="pinball")[-1]
        self.assertIn("P3DS_ROOT='/h/p'", script)
        self.assertIn("P3DS_PINBALL='/r/p.gba'", script)
        self.assertIn("pinball_build.sh", script)

    def test_sd_copy_puts_no_rom_on_the_card(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            out, sd = os.path.join(tmp, "out"), os.path.join(tmp, "sd")
            os.makedirs(os.path.join(out, "Pinball")); os.makedirs(os.path.join(sd, "3ds", "pinball-rs"))
            open(os.path.join(out, "Pinball", "pinball-rs.3dsx"), "wb").write(b"pb")
            open(os.path.join(out, "Pinball", "pinball-rs.cia"), "wb").write(b"cia")
            open(os.path.join(sd, "3ds", "pinball-rs", "pinball.sav"), "wb").write(b"save")
            rom = os.path.join(tmp, "p.gba"); open(rom, "wb").write(b"rom")
            ok, msg, d = b.sd_copy("pinball", out, sd, rom, log=lambda *_: None)
            self.assertTrue(ok, msg)
            self.assertEqual(sorted(os.listdir(d)), ["pinball-rs.3dsx", "pinball.sav", "save_backups"])
            self.assertEqual(open(os.path.join(d, "pinball.sav"), "rb").read(), b"save")
            self.assertEqual(len(os.listdir(os.path.join(d, "save_backups"))), 1)
            self.assertTrue(os.path.isfile(os.path.join(sd, "cias", "pinball-rs.cia")))

class Black2White2(unittest.TestCase):
    def _rom(self, code):
        import tempfile
        f = os.path.join(tempfile.mkdtemp(), "x.nds")
        with open(f, "wb") as h:
            h.write(b"POKEMON B2".ljust(12, b"\0") + code + b"\0" * 0x200)
        return f

    def test_files_recognised_and_kept_out_of_other_boxes(self):
        b2, w2, ss = self._rom(b"IREO"), self._rom(b"IRDO"), self._rom(b"IPGE")
        self.assertEqual(b.identify_game_file(b2), "black2")
        self.assertEqual(b.identify_game_file(w2), "white2")
        self.assertFalse(b.rom_report(b2, "black2")[0])      # right game, not the exact dump
        old = b.B2_SHA1, b.W2_SHA1
        b.B2_SHA1, b.W2_SHA1 = b._sha1(b2), b._sha1(w2)
        try:
            self.assertTrue(b.rom_report(b2, "black2")[0])
            self.assertTrue(b.rom_report(w2, "white2")[0])
        finally:
            b.B2_SHA1, b.W2_SHA1 = old
        self.assertFalse(b.rom_report(w2, "black2")[0])
        self.assertIn("White 2", b.rom_report(w2, "black2")[1])
        self.assertFalse(b.rom_report(b2, "white2")[0])
        self.assertIn("Black 2", b.rom_report(b2, "white2")[1])
        self.assertFalse(b.rom_report(b2, "platinum")[0])
        self.assertIn("Black 2 or White 2", b.rom_report(b2, "platinum")[1])
        self.assertFalse(b.rom_report(ss, "black2")[0])
        self.assertIn("SoulSilver", b.rom_report(ss, "black2")[1])

    def test_shared_repo_separate_outputs(self):
        g2, gw = b.GAMES["black2"], b.GAMES["white2"]
        self.assertEqual(g2["script"], "b2w2_build.sh")
        self.assertEqual(g2["repo"], gw["repo"])
        self.assertEqual(g2["repo"], "b2w2repo")
        self.assertEqual(g2["folders"], gw["folders"])
        self.assertNotEqual(b.SD_LAYOUT["black2"][0], b.SD_LAYOUT["white2"][0])
        self.assertIsNone(b.SD_LAYOUT["black2"][3])
        self.assertIsNone(b.SD_LAYOUT["white2"][3])
        self.assertEqual(b.selected_games({"want_b2": True, "want_w2": True}), ["black2", "white2"])
        self.assertEqual(b.plan_for("black2", "auto", {"cia": True}, ["setup"]),
                         [(True, ["setup"]), (False, ["stage", "build", "cia", "deploy"])])
        self.assertEqual(b.plan_for("white2", "quick", {}), [(False, ["build", "deploy"])])
        script = b.build_command({"b2w2repo": "/h/bw", "black2": "/r/b2.nds", "white2": "/r/w2.nds"}, False, ["check"], game="black2")[-1]
        self.assertIn("P3DS_ROOT='/h/bw'", script)
        self.assertIn("P3DS_B2W2_GAME=b2", script)
        self.assertIn("P3DS_BLACK2", script)
        self.assertIn("b2w2_build.sh", script)
        wscript = b.build_command({"b2w2repo": "/h/bw", "white2": "/r/w2.nds"}, False, ["check"], game="white2")[-1]
        self.assertIn("P3DS_B2W2_GAME=w2", wscript)
        plat = b.build_command({"repo": "/h/p", "platinum": "/r/p.nds"}, False, ["check"], game="platinum")[-1]
        self.assertNotIn("b2w2_build.sh", plat)
        self.assertNotIn("P3DS_B2W2_GAME", plat)

    def test_sd_copy_stages_data_and_leaves_the_other_game_alone(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            out, sd = os.path.join(tmp, "out"), os.path.join(tmp, "sd")
            bdir = os.path.join(out, "Black 2")
            os.makedirs(os.path.join(bdir, "nitrofs", "a"))
            os.makedirs(os.path.join(bdir, "overlays"))
            os.makedirs(os.path.join(sd, "3ds", "white2_3ds"))
            open(os.path.join(bdir, "black2_3ds.3dsx"), "wb").write(b"b2")
            open(os.path.join(bdir, "black2_3ds.cia"), "wb").write(b"cia")
            open(os.path.join(bdir, "nitrofs", "a", "file"), "wb").write(b"fs")
            open(os.path.join(bdir, "overlays", "arm9_ovt.bin"), "wb").write(b"ovt")
            open(os.path.join(bdir, "rom_header.bin"), "wb").write(b"hdr")
            wdir = os.path.join(sd, "3ds", "white2_3ds")
            open(os.path.join(wdir, "white2_3ds.3dsx"), "wb").write(b"W2")
            before = {n: open(os.path.join(wdir, n), "rb").read() for n in os.listdir(wdir)}
            rom = os.path.join(tmp, "b2.nds"); open(rom, "wb").write(b"rom")
            ok, msg, d = b.sd_copy("black2", out, sd, rom, log=lambda *_: None)
            self.assertTrue(ok, msg)
            self.assertEqual(os.path.normpath(d), os.path.join(sd, "3ds", "black2_3ds"))
            names = set(os.listdir(d))
            self.assertIn("black2_3ds.3dsx", names)
            self.assertIn("nitrofs", names)
            self.assertIn("overlays", names)
            self.assertIn("rom_header.bin", names)
            self.assertNotIn("black2.nds", names)
            self.assertEqual(open(os.path.join(d, "nitrofs", "a", "file"), "rb").read(), b"fs")
            self.assertEqual(open(os.path.join(d, "overlays", "arm9_ovt.bin"), "rb").read(), b"ovt")
            self.assertTrue(os.path.isfile(os.path.join(sd, "cias", "black2_3ds.cia")))
            self.assertEqual({n: open(os.path.join(wdir, n), "rb").read() for n in os.listdir(wdir)}, before)



if __name__ == "__main__":
    unittest.main()
