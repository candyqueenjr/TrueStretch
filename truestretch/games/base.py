"""What every supported game provides. Add a new game by subclassing Game and listing it in games/__init__.py."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class InstallInfo:
    installed: bool = False
    install_dir: Path = None
    game_exe: Path = None
    launcher: Path = None
    config_root: Path = None
    icon: Path = None
    region: str = None
    found_via: str = None
    extra: dict = field(default_factory=dict)


@dataclass
class ConfigTarget:
    """One config file the game reads (for Valorant: one per account, plus the default template)."""
    key: str
    label: str
    path: Path
    last_used: datetime
    current: str            # human summary of what it's set to now
    stretched: bool
    read_only: bool
    is_default: bool = False
    last_signed_in: bool = False


@dataclass
class Tweak:
    """An optional Windows setting for the game, shown as a toggle."""
    id: str
    title: str
    description: str
    is_on: callable
    set_on: callable
    unavailable_reason: str = None


@dataclass
class Preset:
    width: int
    height: int
    aspect: str
    note: str = ""
    tip: str = ""        # one sentence: who this size is for (tile tooltip, website guide)


@dataclass
class GuideStep:
    title: str
    detail: str


class Game:
    id = ""
    name = ""
    publisher = ""
    process_names = ()
    launcher_names = ()         # the launcher's own processes, () when it can't be told
    coming_soon = False
    presets = []
    window_modes = {}
    patchlines = {}

    def default_settings(self):
        return {}

    def detect(self) -> InstallInfo:
        raise NotImplementedError

    def quick_installed(self) -> bool:
        """A cheap "is it on this PC now?" (no drive-wide search, no log reading), asked every few seconds while
        the game is missing so TrueStretch notices an install by itself."""
        return False

    def targets(self, info) -> list:
        return []

    def apply_target(self, target, width, height, settings, backups, monitor=None):
        """monitor: (Windows monitor device id, display index) of the screen the game should use, or None."""
        raise NotImplementedError

    def restore_target(self, target, backups, normal_size):
        raise NotImplementedError

    def quick_launcher(self):
        """Cheap look for the launcher only (used while the game is there but its launcher is missing)."""
        return False

    def tweaks(self, info) -> list:
        return []

    def launch(self, info, settings):
        raise NotImplementedError

    def is_running(self, processes):
        return any(p.lower() in processes for p in self.process_names)

    def launcher_running(self, processes):
        """True / False, or None when this game has no known launcher process (or the list couldn't be read)."""
        if not self.launcher_names or not processes:
            return None
        return any(p.lower() in processes for p in self.launcher_names)


class ComingSoon(Game):
    coming_soon = True

    def __init__(self, game_id, name, publisher):
        self.id, self.name, self.publisher = game_id, name, publisher

    def detect(self):
        return InstallInfo()
