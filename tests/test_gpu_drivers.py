"""AMD (truestretch/amd.py) and Intel (truestretch/intel.py) driver paths against FAKE driver libraries.

This PC has no AMD card, and the real Intel library must not get custom resolutions from a test. The fakes answer
the way the AMD Display Library (ADL) and the Intel Graphics Control Library (IGCL) document it - filling the
structures they get by pointer - so the code that reads screens, lists and adds custom resolutions and sets
stretched scaling runs line by line without any hardware. NOT a substitute for a real Radeon / Intel Arc report.
"""
import ctypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from truestretch import amd, intel                                    # noqa: E402

FAILED = []


def check(c, t):
    print(("PASS " if c else "FAIL ") + t)
    if not c:
        FAILED.append(t)


class FakeFn:
    def __init__(self, impl):
        self.impl, self.restype = impl, None

    def __call__(self, *args):
        return self.impl(*args)


class FakeDll:
    """getattr(dll, name, None) like ctypes: only the functions given exist."""
    def __init__(self, **impls):
        self.calls = []
        self._fns = {n: FakeFn(self._logged(n, f)) for n, f in impls.items()}

    def _logged(self, name, fn):
        def run(*args):
            self.calls.append(name)
            return fn(*args)
        return run

    def __getattr__(self, name):
        try:
            return self.__dict__["_fns"][name]
        except KeyError:
            raise AttributeError(name) from None

    def names(self):
        return list(self.calls)


def out(arg):
    """The object behind ctypes.byref(x)."""
    return arg._obj


# =============================================== AMD ==============================================================
keep = []
amd_state = {"modes": [(1280, 960, 60)], "valid": 1, "added": [], "set": [], "fail_set": set(), "validate": True}


def adl_displays(adapter, num, ptr, _):
    D = amd.DISPLAY_CONNECTED | amd.DISPLAY_MAPPED
    if adapter == 2:
        return -1                                     # this adapter can't list its screens: skipped
    rows = (amd._DisplayInfo * 4)()
    for i, (logical, owner, value) in enumerate([(0, adapter, D), (0, adapter, D),           # duplicate entry
                                                 (1, adapter, amd.DISPLAY_CONNECTED),        # not mapped
                                                 (2, adapter + 7, D)]):                      # other adapter's
        rows[i].displayID.iDisplayLogicalIndex = logical
        rows[i].displayID.iDisplayLogicalAdapterIndex = owner
        rows[i].iDisplayInfoValue = value
    keep.append(rows)
    out(num).value = 4
    out(ptr).contents = rows[0]
    return 0


def adl_adapters(infos, size):
    for i, (name, present) in enumerate([(b"\\\\.\\DISPLAY1", 1), (b"\\\\.\\DISPLAY1", 0), (b"\\\\.\\DISPLAY3", 1),
                                         (b"", 1)]):
        infos[i].iAdapterIndex = i
        infos[i].strDisplayName = name
        infos[i].iPresent = present
    return 0


def adl_mode_num(a, d, n):
    out(n).value = len(amd_state["modes"])
    return 0


def adl_mode_list(a, d, modes, size):
    for i, (w, h, hz) in enumerate(amd_state["modes"]):
        modes[i].iModeWidth, modes[i].iModeHeight, modes[i].iRefreshRate = w, h, hz
    return 1                                          # ADL_OK_WARNING counts as success


def adl_validate(a, d, mode, valid):
    if not amd_state["validate"]:
        return -8                                     # older driver: no validation
    out(valid).value = amd_state["valid"]
    return 0


def adl_add(a, d, mode):
    if mode.iRefreshRate in amd_state.get("refuse_hz", ()):
        return -1
    amd_state["added"].append((mode.iModeWidth, mode.iModeHeight, mode.iBaseModeWidth, mode.iRefreshRate))
    return 0


def adl_setter(name):
    def run(a, d, value):
        if name in amd_state["fail_set"]:
            return -1
        amd_state["set"].append((name, value))
        return 0
    return run


def adl_count(c):
    out(c).value = 4
    return 0


def make_amd_dll():
    return FakeDll(ADL_Main_Control_Create=lambda malloc, flag: 0, ADL_Main_Control_Destroy=lambda: 0,
                   ADL_Adapter_NumberOfAdapters_Get=adl_count, ADL_Adapter_AdapterInfo_Get=adl_adapters,
                   ADL_Display_DisplayInfo_Get=adl_displays, ADL_Display_CustomizedModeListNum_Get=adl_mode_num,
                   ADL_Display_CustomizedModeList_Get=adl_mode_list, ADL_Display_CustomizedMode_Validate=adl_validate,
                   ADL_Display_CustomizedMode_Add=adl_add,
                   ADL_Display_PreservedAspectRatio_Set=adl_setter("ADL_Display_PreservedAspectRatio_Set"),
                   ADL_Display_ImageExpansion_Set=adl_setter("ADL_Display_ImageExpansion_Set"))


real_cdll = ctypes.CDLL
loaded = []


def cdll_amd(name):
    loaded.append(name)
    if name == "atiadlxx.dll":
        raise OSError("not found")                    # 32-bit-only driver: the second name is tried
    return make_amd_dll()


amd.ctypes.CDLL = cdll_amd
try:
    api = amd.AmdApi()
finally:
    amd.ctypes.CDLL = real_cdll
check(loaded == ["atiadlxx.dll", "atiadlxy.dll"], "AMD: the 64-bit library first, then the other name")
check(api.dll.names() == ["ADL_Main_Control_Create"], "AMD: ADL started with our allocator")
check(amd._adl_malloc(64) and len(amd._keep[-1]) == 64, "AMD: the allocator hands out memory it keeps alive")

found = api.displays()
check([(d.adapter, d.display, d.device) for d in found] == [(0, 0, "\\\\.\\DISPLAY1")],
      f"AMD: one screen - duplicates, unmapped, other adapters', absent and failing adapters skipped ({found})")
check("DISPLAY1" in repr(found[0]), "AMD: readable repr for the log")
disp = api.display_for("\\\\.\\display1")
check(disp is not None and api.display_for("\\\\.\\DISPLAY9") is None and api.display_for(None) is None,
      "AMD: display_for matches the Windows name, case-insensitive")
check(api.custom_modes(disp) == [(1280, 960, 60)], "AMD: custom resolutions listed (OK_WARNING accepted)")
check(api.add_custom_mode(disp, 1280, 960, 60, 1920, 1080) is False and not amd_state["added"],
      "AMD: a size that is already there isn't added twice")
check(api.add_custom_mode(disp, 1440, 1080, 144.0, 1920, 1080) and amd_state["added"] == [(1440, 1080, 1920, 144)],
      "AMD: a new size is validated and added, scaled from the native base mode")
amd_state["valid"] = 0
try:
    api.add_custom_mode(disp, 1080, 1080, 60, 1920, 1080)
    check(False, "AMD: a size the driver rejects raises")
except OSError as exc:
    check("won't accept 1080 x 1080" in str(exc), f"AMD: a size the driver rejects raises in words ({exc})")
amd_state["valid"], amd_state["refuse_hz"] = 1, (144, 75)
amd_state["added"].clear()
check(api.add_custom_mode(disp, 1568, 1080, 144, 1920, 1080, [75, 144, 60]) and amd_state["added"] == [(1568, 1080, 1920, 60)],
      "AMD: refused at the fastest rate: the rate in use, then slower ones, each asked once")
amd_state["refuse_hz"] = (144, 75, 60)
try:
    api.add_custom_mode(disp, 1568, 1080, 144, 1920, 1080, [75, 60])
    check(False, "AMD: refused at every rate raises")
except OSError:
    check(True, "AMD: refused at every rate raises (the closest built-in size is used then)")
amd_state["valid"], amd_state["refuse_hz"] = 0, ()
amd_state["validate"] = False
check(api.add_custom_mode(disp, 1600, 1080, 60, 1920, 1080), "AMD: an older driver without validation: just try")
check(api.full_panel(disp) and amd_state["set"] == [("ADL_Display_PreservedAspectRatio_Set", 0),
                                                    ("ADL_Display_ImageExpansion_Set", 1)],
      "AMD: Full panel = aspect ratio off + image expansion on")
amd_state["fail_set"] = {"ADL_Display_PreservedAspectRatio_Set", "ADL_Display_ImageExpansion_Set"}
check(api.full_panel(disp) is False, "AMD: neither setting accepted: False (logged, no crash)")
amd_state["modes"] = []
check(api.custom_modes(disp) == [], "AMD: no custom resolutions: empty list")
try:
    api._call("ADL_Missing_Function")
    check(False, "AMD: a function the driver lacks raises")
except OSError as exc:
    check("isn't in this AMD driver" in str(exc), "AMD: a function the driver lacks raises OSError in words")
try:
    api._call("ADL_Display_CustomizedMode_Add", 0, 0, amd._CustomMode())
    amd_state_ok = True
except OSError:
    amd_state_ok = False
check(amd_state_ok, "AMD: plain success passes through")
api.close()
check(api.dll.names()[-1] == "ADL_Main_Control_Destroy", "AMD: close() shuts ADL down")
api.dll = FakeDll()
api.close()
check(True, "AMD: close() on a broken library doesn't raise")
empty = amd.AmdApi.__new__(amd.AmdApi)
empty.dll = FakeDll(ADL_Adapter_NumberOfAdapters_Get=lambda c: 0)
check(empty.displays() == [], "AMD: no adapters: no screens")
amd.ctypes.CDLL = lambda name: (_ for _ in ()).throw(OSError("missing"))
try:
    amd.AmdApi()
    check(False, "AMD: no Radeon driver raises")
except OSError as exc:
    check("no Radeon driver" in str(exc), f"AMD: no Radeon driver raises in words ({exc})")
finally:
    amd.ctypes.CDLL = real_cdll


# =============================================== Intel ============================================================
it = {"init_old": True, "modes": [(1280, 960)], "add": 0, "added": [], "scaling": (False, 0), "caps": 0, "set": []}
DEV, OUT_ON, OUT_OFF, OUT_BAD = 0x1000, 0x2000, 0x2008, 0x2010


def ctl_init(args, handle):
    a = out(args)
    if it["init_old"] and a.AppVersion == (1 << 16) | 1:
        a.SupportedVersion = 1 << 16
        return 0x40000009                             # "unsupported version" - tells what it speaks
    out(handle).value = 0xABC
    return 0


def ctl_devices(handle, count, devices):
    out(count).value = 1
    if devices is not None:
        devices[0] = DEV
    return 0


def ctl_outputs(dev, n, outs):
    if dev.value != DEV:
        return 1
    out(n).value = 3
    if outs is not None:
        outs[0], outs[1], outs[2] = OUT_ON, OUT_OFF, OUT_BAD
    return 0


def ctl_props(o, props):
    if o.value == OUT_BAD:
        return 0x40000001
    p = out(props)
    p.DisplayConfigFlags = intel.DISPLAY_ACTIVE if o.value == OUT_ON else 0
    p.Os_display_encoder_handle.WindowsDisplayEncoderID = 7
    p.Display_Timing_Info.HActive, p.Display_Timing_Info.VActive = 1920, 1080
    return 0


def ctl_custom(o, args):
    a = out(args)
    if a.CustomModeOpType == intel.OP_GET:
        a.NumOfModes = len(it["modes"])
        if a.pCustomSrcModeList:
            for i, (w, h) in enumerate(it["modes"]):
                a.pCustomSrcModeList[i].SourceX, a.pCustomSrcModeList[i].SourceY = w, h
        return 0
    if it["add"]:
        return it["add"]
    m = a.pCustomSrcModeList[0]
    it["added"].append((m.SourceX, m.SourceY))
    return 0


def ctl_get_scaling(o, s):
    out(s).Enable, out(s).ScalingType = it["scaling"]
    return 0


def ctl_caps(o, caps):
    out(caps).SupportedScaling = it["caps"]
    return 0


def ctl_set_scaling(o, s):
    it["set"].append((out(s).Enable, out(s).ScalingType, out(s).HardwareModeSet))
    return 0


def make_intel_dll():
    return FakeDll(ctlInit=ctl_init, ctlClose=lambda h: 0, ctlEnumerateDevices=ctl_devices,
                   ctlEnumerateDisplayOutputs=ctl_outputs, ctlGetDisplayProperties=ctl_props,
                   ctlGetSetCustomMode=ctl_custom, ctlGetCurrentScaling=ctl_get_scaling,
                   ctlGetSupportedScalingCapability=ctl_caps, ctlSetCurrentScaling=ctl_set_scaling)


intel.ctypes.CDLL = lambda name: make_intel_dll()
try:
    api = intel.IntelApi()
finally:
    intel.ctypes.CDLL = real_cdll
check(api.dll.names() == ["ctlInit", "ctlInit"] and api.handle.value == 0xABC,
      "Intel: an older driver that only speaks 1.0 is asked again with its own version")
outs = api.outputs()
check(len(outs) == 1 and (outs[0].target_id, outs[0].width, outs[0].height) == (7, 1920, 1080),
      f"Intel: only the active output; inactive and unreadable ones skipped ({outs})")
check("1920x1080" in repr(outs[0]), "Intel: readable repr for the log")
o = api.output_for(7)
check(o is not None and api.output_for(8) is None, "Intel: output_for matches the Windows target id")
check(api.custom_modes(o) == [(1280, 960)], "Intel: custom resolutions listed (count first, then the list)")
it["modes"] = []
check(api.custom_modes(o) == [], "Intel: none yet: empty list")
check(api.add_custom_mode(o, 1440, 1080) and it["added"] == [(1440, 1080)], "Intel: a new size is added")
for code in intel.CUSTOM_MODE_EXISTS:
    it["add"] = code
    check(api.add_custom_mode(o, 1280, 960) is False, f"Intel: 'already exists' ({code:#x}) = not added, no error")
it["add"] = 0x40000002
try:
    api.add_custom_mode(o, 1080, 1080)
    check(False, "Intel: a real driver error raises")
except OSError as exc:
    check("0x40000002" in str(exc), f"Intel: a real driver error raises with its code ({exc})")
check(api.scaling(o) == intel.SCALING_IDENTITY, "Intel: scaling off reads as identity")
it["scaling"] = (True, intel.SCALING_ASPECT)
check(api.scaling(o) == intel.SCALING_ASPECT, "Intel: the current scaling type")
check(not api.supports_stretch(o), "Intel: no stretched scaling on this output")
it["caps"] = intel.SCALING_ASPECT | intel.SCALING_STRETCHED
check(api.supports_stretch(o), "Intel: stretched scaling supported")
api.set_scaling(o)
check(it["set"] == [(True, intel.SCALING_STRETCHED, False)], "Intel: set_scaling = enabled, Stretched, no mode set")
try:
    api._call("ctlNothing")
    check(False, "Intel: a missing function raises")
except OSError as exc:
    check("isn't in this Intel driver" in str(exc), "Intel: a missing function raises OSError in words")
api.close()
check(api.dll.names()[-1] == "ctlClose", "Intel: close() releases the library")
api.dll = FakeDll()
api.close()
check(True, "Intel: close() on a broken library doesn't raise")
it["init_old"] = False


def broken_init(args, handle):
    return 0x40000005                                # any other error: no second try


intel.ctypes.CDLL = lambda name: FakeDll(ctlInit=broken_init)
try:
    intel.IntelApi()
    check(False, "Intel: a failing start raises")
except OSError as exc:
    check("ctlInit failed" in str(exc), f"Intel: a failing start raises ({exc})")
intel.ctypes.CDLL = lambda name: (_ for _ in ()).throw(OSError("missing"))
try:
    intel.IntelApi()
    check(False, "Intel: no library raises")
except OSError as exc:
    check("isn't installed" in str(exc), f"Intel: no ControlLib.dll raises in words ({exc})")
finally:
    intel.ctypes.CDLL = real_cdll

print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED")
sys.exit(1 if FAILED else 0)
