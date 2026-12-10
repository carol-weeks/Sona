#!/usr/bin/env python3
"""checks/maker-tuning-test.py: Maker Tuning (sona-tools/sona-tune), tried
on made-up computers and made-up maker downloads.

    python3 checks/maker-tuning-test.py [SONA FOLDER]

Every driver file here is written by hand for this test (a few lines in the
shape of a maker's file); no maker's own file is in Sona. It checks:
  - finding the computer: maker, motherboard or laptop, sound chips, the
    pins wired to built-in speakers, HDMI chips left out;
  - the makers' lists (ASUS's support site, Lenovo's catalogs), answered
    from files: the right sound driver is picked, a newer BIOS is noticed,
    HP and Dell say "not yet";
  - downloading: only from the maker's own site, and only a file whose
    checksum is the one the list gives;
  - unpacking: only .inf and .xml files come out, nothing outside its folder;
  - pin settings from a setup file (PinConfigOverrideVerbs), for this exact
    chip only, written as a Linux early patch, and that patch checked
    before it may go into the system;
  - Dolby's speaker tuning: the right position and setting, 1/16 dB, and an
    equalizer whose sound is that curve;
  - the PipeWire configuration made from it.
"""

import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

SONA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..")
WORK = tempfile.mkdtemp(prefix="maker-tuning-test-")
os.environ["XDG_CACHE_HOME"] = os.path.join(WORK, "cache")
os.environ["XDG_CONFIG_HOME"] = os.path.join(WORK, "config")
os.environ["SONA_TUNE_WEB_DIR"] = os.path.join(WORK, "web")
os.makedirs(os.environ["SONA_TUNE_WEB_DIR"])


def load():
    path = os.path.join(SONA, "sona-tools", "sona-tune")
    loader = importlib.machinery.SourceFileLoader("sona_tune", path)
    spec = importlib.util.spec_from_loader("sona_tune", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


failed = []
passed = 0


def check(cond, what):
    global passed
    if cond:
        passed += 1
    else:
        failed.append(what)
        print("FAIL:", what)


def write(root, path, text):
    p = os.path.join(root, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text + "\n")


def machine(root, dmi, codecs, devices=(), battery=False):
    """A made-up /sys."""
    for k, v in dmi.items():
        write(root, f"sys/class/dmi/id/{k}", v)
    for card, vendor, sub, name, pins, pci in codecs:
        c = f"sys/class/sound/hwC{card}D0"
        write(root, f"{c}/vendor_id", f"0x{vendor:08x}")
        write(root, f"{c}/subsystem_id", f"0x{sub:08x}")
        write(root, f"{c}/chip_name", name)
        write(root, f"{c}/init_pin_configs",
              "\n".join(f"0x{n:02x} 0x{v:08x}" for n, v in pins.items()))
        if pci:
            write(root, f"sys/class/sound/card{card}/device/subsystem_vendor", f"0x{pci[0]:04x}")
            write(root, f"sys/class/sound/card{card}/device/subsystem_device", f"0x{pci[1]:04x}")
    for slot, cls, ven, dev, driver in devices:
        d = f"sys/bus/pci/devices/{slot}"
        write(root, f"{d}/class", f"0x{cls:06x}")
        write(root, f"{d}/vendor", f"0x{ven:04x}")
        write(root, f"{d}/device", f"0x{dev:04x}")
        if driver:
            os.makedirs(os.path.join(root, "sys/bus/pci/drivers", driver), exist_ok=True)
            os.symlink(os.path.join(root, "sys/bus/pci/drivers", driver),
                       os.path.join(root, d, "driver"))
    if battery:
        write(root, "sys/class/power_supply/BAT0/type", "Battery")
        write(root, "sys/class/power_supply/BAT0/charge_control_end_threshold", "100")


def web(t, url, data):
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(os.path.join(os.environ["SONA_TUNE_WEB_DIR"], t.web_name(url)), mode) as f:
        f.write(data)


# A sound chip of a made-up laptop: speakers on pins 0x14 and 0x17, a
# headphone socket on 0x21, an internal microphone on 0x12.
LAPTOP_PINS = {0x12: 0x90a60130, 0x14: 0x90170110, 0x17: 0x411111f0, 0x21: 0x03211040}

# A hand-written setup file in the shape of a maker's: two chips, each with
# its own install section; the one for subsystem 17AA1234 sets pin 0x17 to
# a second speaker (0x90170120) and pin 0x14 to what it already is.
INF = r"""; made up for Sona's checks
[Version]
Signature="$WINDOWS NT$"

[Manufacturer]
%MfgName% = Models,NTamd64

[Models.NTamd64]
"Sound" = LaptopA, HDAUDIO\FUNC_01&VEN_10EC&DEV_0287&SUBSYS_17AA1234 ; the test laptop
"Sound" = LaptopB, HDAUDIO\FUNC_01&VEN_10EC&DEV_0287&SUBSYS_17AA9999

[LaptopA.NTamd64]
AddReg = Common.AddReg, PinsA.AddReg

[LaptopB.NTamd64]
AddReg = PinsB.AddReg

[Common.AddReg]
HKR,Settings,Something,0x00010001,1

[PinsA.AddReg]
HKR,PinConfigOverrideVerbs,0000,0x1,20,1c,77,01
HKR,PinConfigOverrideVerbs,0001,0x1,01,1d,77,01
HKR,PinConfigOverrideVerbs,0002,0x1,17,1e,77,01
HKR,PinConfigOverrideVerbs,0003,0x1,90,1f,77,01
HKR,,PinConfigOverrideVerbs,1,10,1c,47,01,01,1d,47,01,17,1e,47,01,90,1f,47,01

[PinsB.AddReg]
HKR,PinConfigOverrideVerbs,0000,0x1,f0,1c,17,01

[Strings]
MfgName = "Made Up"
"""

# A hand-written Dolby tuning file in the shape of Dolby's: 20 bands, two
# positions of the laptop, a preset, and settings that must not be picked.
FREQS = "47,141,234,328,469,656,844,1031,1313,1688,2250,3000,3750,4688,5813,7125,9000,11250,13875,19688"
LAPTOP_L = "0,32,96,64,0,-48,-64,-80,-80,-32,0,16,32,64,64,32,48,16,0,32"
LAPTOP_R = "0,32,96,64,0,-48,-64,-80,-64,0,16,16,32,48,64,48,32,0,0,32"
DOLBY = f"""<?xml version="1.0" encoding="utf-8"?>
<device_data>
  <tuning_version value="7"/>
  <constant>
    <band_20_freq fs_44100="1" fs_48000="{FREQS}"/>
    <array_20_zero target="0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0"/>
    <made_up_preset target="16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16"/>
  </constant>
  <endpoint type="internal_speaker" operating_mode="normal">
    <profile type="dynamic"><tuning-vlldp>
      <audio-optimizer-enable value="1"/>
      <audio-optimizer-bands><ch_00 preset="made_up_preset"/><ch_01 preset="made_up_preset"/></audio-optimizer-bands>
    </tuning-vlldp></profile>
  </endpoint>
  <endpoint type="internal_speaker" operating_mode="laptop">
    <profile type="music"><tuning-vlldp>
      <audio-optimizer-enable value="1"/>
      <audio-optimizer-bands><ch_00 value="{",".join(["160"] * 20)}"/></audio-optimizer-bands>
    </tuning-vlldp></profile>
    <profile type="dynamic"><tuning-vlldp>
      <audio-optimizer-enable value="1"/>
      <audio-optimizer-bands><ch_00 value="{LAPTOP_L}"/><ch_01 value="{LAPTOP_R}"/><ch_02 preset="array_20_zero"/></audio-optimizer-bands>
    </tuning-vlldp></profile>
  </endpoint>
  <endpoint type="headphone" operating_mode="laptop">
    <profile type="dynamic"><tuning-vlldp>
      <audio-optimizer-enable value="1"/>
      <audio-optimizer-bands><ch_00 value="{",".join(["-160"] * 20)}"/></audio-optimizer-bands>
    </tuning-vlldp></profile>
  </endpoint>
</device_data>
"""


def driver_zip(extra=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Win64/Realtek/Codec/HDXMADEUP.inf", INF.encode("utf-16"))
        z.writestr("Win64/Dolby/DEV_0287_SUBSYS_17AA1234_PCI_SUBSYS_567817AA.xml", DOLBY)
        z.writestr("Win64/Dolby/DEV_0287_SUBSYS_17AA9999_PCI_SUBSYS_000017AA.xml",
                   DOLBY.replace(LAPTOP_L, ",".join(["-100"] * 20)))
        z.writestr("Win64/Realtek/RTKVHD64.sys", b"not unpacked")
        z.writestr("setup.exe", b"MZ not run")
        for name, data in extra:
            z.writestr(name, data)
    return buf.getvalue()


def main():
    t = load()

    # ----- finding the computer -----
    asus_root = os.path.join(WORK, "asus")
    machine(asus_root, {"sys_vendor": "iBUYPOWER", "product_name": "Some Desktop",
                        "board_vendor": "ASUSTeK COMPUTER INC.", "board_name": "MADE-UP B999M",
                        "bios_version": "1803", "chassis_type": "3"},
            [(2, 0x10de00af, 0x10de0000, "Nvidia GPU HDMI/DP", {}, (0x10de, 0)),
             (3, 0x10ec0897, 0x10431111, "ALC897",
              {0x14: 0x01014010, 0x1b: 0x02214020}, (0x1043, 0x1111))],
            devices=[("0000:83:00.0", 0x028000, 0x10ec, 0xb851, "rtw89_8851be"),
                     ("0000:84:00.0", 0x020000, 0x10ec, 0x8125, "")])
    t.SYSROOT = asus_root
    m = t.identify()
    check(m["maker"] == "asus" and m["kind"] == "motherboard",
          "a shop-built computer with an ASUS board is looked up at ASUS, as a motherboard")
    check(not m["laptop"], "a desktop is not a laptop")
    chips = [c for c in m["codecs"] if not t.is_hdmi(c)]
    check([c["name"] for c in chips] == ["ALC897"], "the HDMI sound chip is left out")
    check(t.speaker_pins(chips[0]) == [], "a desktop board has no built-in speakers")
    check(t.asus_models(m) == ["MADE-UP B999M"], "a motherboard is looked up by its board name")

    lenovo_root = os.path.join(WORK, "lenovo")
    machine(lenovo_root, {"sys_vendor": "LENOVO", "product_name": "99ZZCTO1WW",
                          "product_family": "Yoga Made Up 14", "board_vendor": "LENOVO",
                          "board_name": "LNV0000", "bios_version": "ABCD20WW",
                          "chassis_type": "10"},
            [(1, 0x10ec0287, 0x17aa1234, "ALC287", LAPTOP_PINS, (0x17aa, 0x5678))],
            battery=True)
    t.SYSROOT = lenovo_root
    lm = t.identify()
    check(lm["maker"] == "lenovo" and lm["laptop"], "a Lenovo laptop is found as one")
    check(t.lenovo_machine_type(lm) == "99ZZ", "Lenovo's machine type is the first four letters")
    check(t.speaker_pins(lm["codecs"][0]) == [0x14], "the built-in speaker pin is found")
    check(t.describe_machine(lm) == "LENOVO Yoga Made Up 14", "a Lenovo is named by its family")
    check(t.asus_models({"kind": "computer", "dmi": {"product_name":
                                                     "ASUS Zenbook 14 UX3405MA_UX3405MA",
                                                     "board_name": "UX3405MA"}})[0] == "UX3405MA",
          "an ASUS laptop is looked up by its short model code")
    check(t.maker_of("HP") == "hp" and t.maker_of("Hewlett-Packard") == "hp"
          and t.maker_of("HPE Foo") == "" and t.maker_of("Dell Inc.") == "dell",
          "makers are told apart by name")

    # ----- pins from a setup file -----
    codec = lm["codecs"][0]
    pins = t.inf_pin_verbs(INF, codec)
    check(pins == {0x17: 0x90170120, 0x14: 0x90170110},
          f"the pins this chip's install section sets are read ({pins})")
    other = dict(codec, subsystem_id=0x17aa9999)
    check(t.inf_pin_verbs(INF, other) == {0x11: 0x000000f0},
          "another chip's section gives that chip's pins only")
    check(t.inf_pin_verbs(INF, dict(codec, subsystem_id=0x17aa0000)) is None,
          "a chip the file doesn't name gets nothing")
    patch = t.pin_patch(codec, {0x17: 0x90170120})
    check(patch == "[codec]\n0x10ec0287 0x17aa1234 0\n\n[pincfg]\n0x17 0x90170120\n",
          "the early patch names the chip and the pin")
    check(t.parse_patch(patch) == patch, "a good patch passes the check unchanged")
    for bad in ("[codec]\n0x10ec0287 0x17aa1234 0\n\n[pincfg]\n0x17 0x90170120\n[model]\nauto\n",
                "[codec]\n0x10ec0287 0x17aa1234 0\n[verb]\n0x20 0x500 0x07\n",
                "[codec]\n0x10ec0287 0x17aa1234 0\n[pincfg]\n0x17 0x90170120; rm -rf /\n",
                "[codec]\n0x10ec0287 0x17aa1234 0\n[pincfg]\n",
                ""):
        try:
            t.parse_patch(bad)
            check(False, f"a wrong patch is refused: {bad!r}")
        except ValueError:
            check(True, "")
    check(t.pin_words(0x90170120) == "Speaker, built in", "a pin setting is said in words")
    check(t.pin_words(0x411111f0) == "not connected", "an unused pin is said as such")

    # ----- Dolby's tuning -----
    dolby_dir = os.path.join(WORK, "dolby")
    write(dolby_dir, "a/DEV_0287_SUBSYS_17AA1234_PCI_SUBSYS_000017AA.xml", DOLBY)
    write(dolby_dir, "b/DEV_0287_SUBSYS_17AA1234_PCI_SUBSYS_567817AA.xml", DOLBY)
    write(dolby_dir, "b/DEV_0287_SUBSYS_17AA9999_PCI_SUBSYS_567817AA.xml", DOLBY)
    files = t.dolby_files(dolby_dir, codec)
    check([os.path.basename(f) for f in files] ==
          ["DEV_0287_SUBSYS_17AA1234_PCI_SUBSYS_567817AA.xml",
           "DEV_0287_SUBSYS_17AA1234_PCI_SUBSYS_000017AA.xml"],
          "the exact Dolby file comes first, another chip's file not at all")
    curve = t.dolby_curve(files[0])
    check(curve["mode"] == "laptop" and curve["profile"] == "dynamic",
          "the laptop position and the Dynamic setting are used")
    check(curve["left"] == [int(x) / 16 for x in LAPTOP_L.split(",")] and
          curve["right"] == [int(x) / 16 for x in LAPTOP_R.split(",")],
          "Dolby's numbers are read as 1/16 dB, a curve for each side")
    check(len(curve["freqs"]) == 20 and curve["freqs"][2] == 234.0, "the 48 kHz bands are used")
    normal = t.dolby_curve(files[0], modes=("normal",))
    check(normal["left"] == [1.0] * 20, "a preset is looked up in the constants")
    eq = t.make_eq(curve)
    for side in ("left", "right"):
        worst = max(abs(curve[side][i] - t.response(eq[side], f))
                    for i, f in enumerate(curve["freqs"]))
        check(worst < 0.1, f"the {side} equalizer sounds like Dolby's curve (off by {worst:.3f} dB)")
    top = max(t.response(eq["left"], f) for f in t.grid())
    check(eq["preamp"] <= -top, "it is turned down enough that it can't clip")
    conf = t.eq_conf(eq, "alsa_output.test.analog-stereo")
    check(conf.count("label = bq_peaking") == 40, "20 bands on each side in the configuration")
    check('target.object = "alsa_output.test.analog-stereo"' in conf,
          "it plays only into the speakers' output")
    check(f'node.name   = "{t.EQ_SINK}"' in conf and "media.class = Audio/Sink" in conf,
          "it is a sound output of its own")
    check(conf.count("{") == conf.count("}") and conf.count("[") == conf.count("]"),
          "the configuration's brackets match")

    # ----- the makers' lists, the download, the whole check -----
    t.SYSROOT = asus_root
    asus = json.dumps({"Status": "SUCCESS", "Result": {"Obj": [
        {"Name": "LAN", "Files": [{"Title": "Some LAN driver"}]},
        {"Name": "Audio", "Files": [
            {"Title": "Realtek Codec Console Application", "Version": "1"},
            {"Title": "Realtek Audio Driver V6.0.1.1 for Windows 11 64-bit.", "Version": "6.0.1.1",
             "ReleaseDate": "2026/01/01", "FileSize": "1 KB",
             "DownloadUrl": {"Global": "https://dlcdnets.asus.com/pub/made-up.zip?model=X"},
             "sha256": "AA"}]}]}})
    q = "website=global&model=MADE-UP+B999M"
    web(t, f"{t.ASUS_API}/GetPDDrivers?{q}&osid=52", asus)
    web(t, f"{t.ASUS_API}/GetPDBIOS?{q}", json.dumps({"Result": {"Obj": [
        {"Name": "BIOS", "Files": [{"Version": "3411", "ReleaseDate": "2026/12/01"}]}]}}))
    pkg = t.asus_find(t.identify())
    check(pkg["version"] == "6.0.1.1" and pkg["url"].startswith("https://dlcdnets.asus.com/"),
          "ASUS: the audio driver is picked, not the console program")
    check(pkg["bios"]["version"] == "3411", "ASUS: the newest BIOS is read")

    # The download must be the maker's file: a different checksum is refused.
    data = driver_zip()
    web(t, pkg["url"], data)
    try:
        t.download(pkg, os.path.join(WORK, "dl1"))
        check(False, "a download with the wrong checksum is refused")
    except RuntimeError as e:
        check("checksum" in str(e), "a download with the wrong checksum is refused")
    try:
        t.download(dict(pkg, url="https://example.com/x.zip", sha256=""), os.path.join(WORK, "dl2"))
        check(False, "a download from somewhere else is refused")
    except RuntimeError as e:
        check("maker's own site" in str(e), "a download from somewhere else is refused")
    pkg["sha256"] = hashlib.sha256(data).hexdigest()
    path = t.download(pkg, os.path.join(WORK, "dl3"))
    out = t.unpack(path, os.path.join(WORK, "unpacked"))
    names = sorted(os.path.relpath(os.path.join(r, f), out)
                   for r, _d, fs in os.walk(out) for f in fs)
    check(names == ["Win64/Dolby/DEV_0287_SUBSYS_17AA1234_PCI_SUBSYS_567817AA.xml",
                    "Win64/Dolby/DEV_0287_SUBSYS_17AA9999_PCI_SUBSYS_000017AA.xml",
                    "Win64/Realtek/Codec/HDXMADEUP.inf"],
          f"only the .inf and .xml files come out ({names})")
    evil = driver_zip([("../../outside.inf", "x"), ("/etc/also-outside.inf", "x")])
    with open(os.path.join(WORK, "evil.zip"), "wb") as f:
        f.write(evil)
    out = t.unpack(os.path.join(WORK, "evil.zip"), os.path.join(WORK, "evil"))
    check(not os.path.exists(os.path.join(WORK, "outside.inf")) and
          all(os.path.realpath(os.path.join(r, f)).startswith(os.path.realpath(out))
              for r, _d, fs in os.walk(out) for f in fs),
          "nothing is unpacked outside its folder")

    # ASUS desktop end to end: no pins of its own, no speakers.
    web(t, pkg["url"], driver_zip())
    asus_pkg = json.loads(asus)
    asus_pkg["Result"]["Obj"][1]["Files"][1]["sha256"] = hashlib.sha256(driver_zip()).hexdigest()
    web(t, f"{t.ASUS_API}/GetPDDrivers?{q}&osid=52", json.dumps(asus_pkg))
    found = t.check(log=lambda *_: None)
    check(found["package"]["maker"] == "ASUS" and not found["tuning"] and not found["pins"],
          "ASUS desktop: the driver is found, nothing for it to tune")
    said = "\n".join(t.summary(found))
    check("no built-in speakers" in said, "it says the desktop has no built-in speakers")
    check("doesn't name this exact sound chip" in said,
          "it says when the driver doesn't name the chip")
    check("newer BIOS" in said and "3411" in said and "EZ Flash" in said,
          "it suggests the newer BIOS, and does not install it")
    check("rtw89_8851be" in said and "no Linux driver is working" in said,
          "it says which other parts Linux drives already")
    check(not os.listdir(os.path.join(t.CACHE, "downloads")),
          "the maker's driver is deleted after it was read")

    # Lenovo laptop end to end: the catalog, the right package, Dolby.
    t.SYSROOT = lenovo_root
    data = driver_zip()
    base = "https://download.lenovo.com/consumer/mobiles"
    catalog = f"""<?xml version="1.0" encoding="utf-8"?><packages>
<package><location>{base}/elevoc_99zz.xml</location><category>Audio</category></package>
<package><location>{base}/audio_99zz.xml</location><category>Audio</category></package>
<package><location>{base}/old_audio_99zz.xml</location><category>Audio</category></package>
<package><location>{base}/bios_99zz.xml</location><category>BIOS UEFI</category></package>
<package><location>https://elsewhere.example/x.xml</location><category>Audio</category></package>
</packages>"""
    web(t, t.LENOVO_CATALOG.format(mt="99ZZ", os="Win11"), catalog)

    def desc(name, title, version, date, crc, pnp="VEN_10EC&amp;DEV_0287"):
        return f"""<?xml version="1.0"?><Package version="{version}">
<Title><Desc id="EN">{title}</Desc></Title><ReleaseDate>{date}</ReleaseDate>
<DetectVersion><_PnPID>{pnp}</_PnPID></DetectVersion>
<Files><Installer><File><Name>{name}</Name><CRC>{crc}</CRC><Size>{len(data)}</Size></File></Installer></Files>
</Package>"""
    sha = hashlib.sha256(data).hexdigest().upper()
    web(t, f"{base}/elevoc_99zz.xml", desc("elevoc.exe", "Elevoc Audio Driver - 11", "5", "2026-12-01", sha))
    web(t, f"{base}/audio_99zz.xml", desc("audio.exe", "Audio Driver - 11", "6.0.2", "2026-11-01", sha))
    web(t, f"{base}/old_audio_99zz.xml", desc("old.exe", "Audio Driver - 11", "6.0.1", "2025-01-01", sha))
    web(t, f"{base}/bios_99zz.xml", desc("bios.exe", "BIOS Update - 11", "ABCD26WW", "2026-10-01", "", pnp=""))
    web(t, f"{base}/audio.exe", data)
    found = t.check(log=lambda *_: None)
    check(found["package"] and found["package"]["version"] == "6.0.2",
          "Lenovo: the newest sound driver is picked, not an add-on")
    check(found["tuning"] and found["tuning"]["file"] ==
          "DEV_0287_SUBSYS_17AA1234_PCI_SUBSYS_567817AA.xml",
          "Lenovo: Dolby's tuning for this exact model is found")
    check(found["pins"] and found["pins"][0]["pins"] == {"0x17": "0x90170120"},
          "only the pins that differ from the BIOS are offered")
    said = "\n".join(t.summary(found))
    check("Speaker tuning found: Dolby" in said and "built-in speakers only" in said,
          "it says what tuning was found and that only the speakers get it")
    check("Pin 0x17: now not connected, the maker's driver makes it Speaker, built in" in said,
          "it says what the pin change is, in words")
    check("ABCD26WW" in said and "fwupd" in said, "a laptop's newer BIOS is mentioned")
    check("stop charging at a limit" in said, "the battery charge limit is suggested")
    check("Headphones, USB headsets and Bluetooth are never changed" in said,
          "it says headphones and headsets are never changed")
    check(json.loads(open(t.FINDINGS).read())["tuning"]["eq"]["left"],
          "the findings are kept for Apply")

    # Not yet: HP and Dell say so plainly.
    for vendor in ("HP", "Dell Inc."):
        root = os.path.join(WORK, vendor.split()[0])
        machine(root, {"sys_vendor": vendor, "product_name": "Made Up", "chassis_type": "10"},
                [(0, 0x10ec0236, 0x103c0000, "ALC236", LAPTOP_PINS, None)])
        t.SYSROOT = root
        found = t.check(log=lambda *_: None)
        check(any("not supported yet" in n for n in found["notes"]) and not found["package"],
              f"{vendor}: says it is not supported yet")

    print(f"Maker Tuning: {passed} checks passed, {len(failed)} failed.")
    shutil.rmtree(WORK, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
