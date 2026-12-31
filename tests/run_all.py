"""Runs the whole TrueStretch test suite. Exit code 0 only if everything passed.

  python tests/run_all.py            source-level tests (needs VALORANT closed for the display/optimizer tests)
  python tests/run_all.py --build    also the compiled-exe tests: self-update cycle, Remove window, Defender launch gate

The optimizer test applies every safe optimization on this PC, verifies it, and undoes it again (files compared
byte for byte). The auto test briefly switches the built-in Intel screen to a stretched mode and back.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
SOURCE = ["test_watch.py", "test_updater.py", "test_source_install.py", "test_omen.py", "test_auto.py", "test_ingame.py", "test_gpupref.py", "test_rendergpu.py", "test_matchperf.py",
          "test_accesskeys.py", "test_pagefile.py", "test_verify_release.py", "test_safety.py", "test_leftover.py", "test_history.py", "test_doctor.py",
          "test_ping.py", "test_readcache.py", "test_powerplan.py", "test_gamecolor.py", "test_aim.py", "test_hotkeys.py", "test_playmode.py", "test_security.py", "test_flows.py", "test_optimizer_undo.py", "test_undoall.py", "test_ui.py", "test_sync_channels.py", "test_optimizer.py", "test_downloads.py", "test_support.py", "test_guides.py", "test_mouse.py", "test_watchdog.py", "test_gpu_drivers.py", "test_update_ui.py", "test_session.py", "test_screens.py", "test_valorant_files.py", "test_brief.py", "test_gpuload.py", "test_settings.py", "test_stretch.py", "test_stretch_view.py", "test_live.py", "test_optimize_board.py", "test_screen_sizes.py", "test_share.py", "test_place.py", "test_wrong.py", "test_language.py", "test_setups.py"]
BUILD = ["e2e_update.py", "e2e_remove.py", "e2e_language.py", "defender_launch.py"]
# --ci: the read-only tests that need no VALORANT, screen or driver (GitHub Actions runners have none of these)
CI = ["test_watch.py", "test_updater.py", "test_source_install.py", "test_ingame.py", "test_matchperf.py", "test_rendergpu.py", "test_pagefile.py", "test_safety.py", "test_leftover.py", "test_history.py", "test_doctor.py",
      "test_ping.py", "test_readcache.py", "test_powerplan.py", "test_gamecolor.py", "test_aim.py", "test_hotkeys.py", "test_playmode.py", "test_security.py", "test_flows.py", "test_optimizer_undo.py", "test_undoall.py", "test_verify_release.py", "test_sync_channels.py", "test_downloads.py", "test_support.py", "test_guides.py", "test_mouse.py", "test_watchdog.py", "test_gpu_drivers.py", "test_update_ui.py", "test_session.py", "test_screens.py", "test_valorant_files.py", "test_brief.py", "test_gpuload.py", "test_settings.py", "test_stretch.py", "test_stretch_view.py", "test_live.py", "test_optimize_board.py", "test_screen_sizes.py", "test_share.py", "test_place.py", "test_wrong.py", "test_language.py", "test_setups.py"]
PASS_MARKERS = ("ALL PASSED", "PASSED")


def valorant_running():
    out = subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower()
    return "valorant-win64-shipping.exe" in out


def run(name):
    proc = subprocess.run([PY, str(HERE / name)], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"},
                          timeout=900)
    out = proc.stdout + proc.stderr
    ok = proc.returncode == 0 and any(m in out for m in PASS_MARKERS) and "FAILED" not in out
    fails = [line for line in out.splitlines() if line.startswith("FAIL") or "Traceback" in line][:8]
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else "\n      " + "\n      ".join(fails or out.splitlines()[-8:])))
    return ok


def main():
    if "--ci" in sys.argv:
        results = [run(n) for n in CI]
        print(f"\n{sum(results)}/{len(results)} passed")
        return 0 if all(results) else 1
    if valorant_running():
        print("VALORANT is running - close it first (the tests change display and game settings).")
        return 2
    names = SOURCE + (BUILD if "--build" in sys.argv else [])
    results = [run(n) for n in names]
    print(f"\n{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
