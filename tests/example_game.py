"""An invented VALORANT for tests: a small install, two accounts (one with an HP OMEN copy), the default file and one log with
ping measurements. Until 3.8.4 some tests read the real game folder of the PC they ran on: they needed the game, said nothing
on a PC without it, and changed real files for a moment. Call make() BEFORE importing truestretch, then use(folder) after."""
import os
import tempfile
from pathlib import Path

ACCOUNTS = ("0123abcd-4567-89ef-0123-456789abcdef-eu", "fedcba98-7654-3210-fedc-ba9876543210-na")
SETTINGS = """[/Script/ShooterGame.ShooterGameUserSettings]\r
bShouldLetterbox=True\r
bLastConfirmedShouldLetterbox=True\r
bUseVSync=False\r
bUseDynamicResolution=False\r
ResolutionSizeX=1920\r
ResolutionSizeY=1080\r
LastUserConfirmedResolutionSizeX=1920\r
LastUserConfirmedResolutionSizeY=1080\r
WindowPosX=0\r
WindowPosY=0\r
FullscreenMode=0\r
LastConfirmedFullscreenMode=0\r
PreferredFullscreenMode=0\r
FrameRateLimit=0.000000\r
\r
[ScalabilityGroups]\r
sg.ResolutionQuality=100.000000\r
sg.TextureQuality=1\r
"""
PING = ("[2026.11.21-19.36.42:097][729]LogPlatformCommon: Platform HTTP Query End. QueryName: [Party_FetchPlayer], URL [GET "
        "https://glz-eu-1.eu.a.pvp.net/parties/v1/players/11111111-2222-3333-4444-555555555555?"
        "aresriot.aws-euc1-prod.eu-gp-frankfurt-1=55&aresriot.aws-euw2-prod.eu-gp-london-1=67"
        "&preferredgamepods=aresriot.aws-euc1-prod.eu-gp-frankfurt-1], @trace_id:abc Response Code: [200]\n")


def make():
    """Writes the files into a temp folder and points %LOCALAPPDATA% there. Returns that folder."""
    root = Path(tempfile.mkdtemp(prefix="ts-game-"))
    os.environ["LOCALAPPDATA"] = str(root)
    saved = root / "VALORANT" / "Saved"
    for name in (*(f"{a}/WindowsClient" for a in ACCOUNTS), "WindowsClient", f"{ACCOUNTS[0]}/WindowsClient/OmenAI/1"):
        folder = saved / "Config" / name
        folder.mkdir(parents=True)
        (folder / "GameUserSettings.ini").write_bytes(SETTINGS.encode())
    (saved / "Logs").mkdir()
    (saved / "Logs" / "ShooterGame.log").write_text(PING, encoding="utf-8")
    return root


def use(root):
    """Makes truestretch find this install and no real one."""
    import truestretch.games.valorant as val
    live = root / "Riot Games" / "VALORANT" / "live"
    exe = live / val.GAME_EXE_REL
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    client = root / "Riot Games" / "Riot Client" / "RiotClientServices.exe"
    client.parent.mkdir(parents=True)
    client.write_bytes(b"MZ")
    val.UNINSTALL_PATHS = ()
    val.RIOT_METADATA = val.RIOT_INSTALLS = root / "none"
    val.fixed_drives = lambda: []
    val.Valorant._search_drives = staticmethod(lambda _drives: live)
