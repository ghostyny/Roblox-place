# Builds place files from the scripts stored inside night_daisy_field.rbxlx
import struct
import xml.etree.ElementTree as ET

SRC = "night_daisy_field.rbxlx"

# ---------- read the Lua sources from the existing file ----------
root = ET.parse(SRC).getroot()
world = fx = None
for item in root.iter("Item"):
    props = item.find("Properties")
    if props is None:
        continue
    name = props.find("string[@name='Name']").text
    src = props.find("ProtectedString[@name='Source']")
    if src is not None and name == "WorldBuilder":
        world = src.text
    if src is not None and name == "ClientFX":
        fx = src.text
assert world and fx, "scripts not found"

# ---------- binary .rbxl writer ----------
SERVICES = {"Workspace", "Lighting", "ServerScriptService", "StarterPlayer",
            "ReplicatedStorage", "Players", "ServerStorage", "StarterGui",
            "StarterPack", "SoundService"}

def pstr(x):
    if isinstance(x, str):
        x = x.encode("utf-8")
    return struct.pack("<I", len(x)) + x

def zz(v):
    return ((v << 1) ^ (v >> 31)) & 0xFFFFFFFF

def ints(vals, delta=False):
    out, prev = [], 0
    for v in vals:
        out.append(zz(v - prev if delta else v))
        prev = v
    b = bytearray()
    for shift in (24, 16, 8, 0):
        for x in out:
            b.append((x >> shift) & 0xFF)
    return bytes(b)

def chunk(name, data):
    name = name.encode("ascii").ljust(4, b"\0")
    return name + struct.pack("<III", 0, len(data), 0) + data

def build_rbxl(instances):
    # instances: list of (class, props dict, parent_index or -1)
    classes = []
    for c, _, _ in instances:
        if c not in classes:
            classes.append(c)
    out = bytearray()
    out += b"<roblox!" + bytes([0x89, 0xFF, 0x0D, 0x0A, 0x1A, 0x0A])
    out += struct.pack("<H", 0)
    out += struct.pack("<ii", len(classes), len(instances))
    out += b"\0" * 8
    out += chunk("META", struct.pack("<I", 1) + pstr("ExplicitAutoJoints") + pstr("true"))
    for cid, c in enumerate(classes):
        ids = [i for i, (cc, _, _) in enumerate(instances) if cc == c]
        data = struct.pack("<I", cid) + pstr(c)
        is_service = c in SERVICES
        data += bytes([1 if is_service else 0])
        data += struct.pack("<I", len(ids))
        data += ints(ids, delta=True)
        if is_service:
            data += b"\x01" * len(ids)
        out += chunk("INST", data)
    for cid, c in enumerate(classes):
        ids = [i for i, (cc, _, _) in enumerate(instances) if cc == c]
        names = []
        for i in ids:
            for k in instances[i][1]:
                if k not in names:
                    names.append(k)
        for pn in names:
            data = struct.pack("<I", cid) + pstr(pn) + bytes([0x01])
            for i in ids:
                data += pstr(instances[i][1][pn])
            out += chunk("PROP", data)
    children = list(range(len(instances)))
    parents = [p for _, _, p in instances]
    data = bytes([0]) + struct.pack("<I", len(instances)) + ints(children, True) + ints(parents, True)
    out += chunk("PRNT", data)
    out += chunk("END", b"</roblox>")
    return bytes(out)

def tree_full():
    return [
        ("Workspace", {"Name": "Workspace"}, -1),
        ("Lighting", {"Name": "Lighting"}, -1),
        ("ServerScriptService", {"Name": "ServerScriptService"}, -1),
        ("Script", {"Name": "WorldBuilder", "Source": world}, 2),
        ("StarterPlayer", {"Name": "StarterPlayer"}, -1),
        ("StarterPlayerScripts", {"Name": "StarterPlayerScripts"}, 4),
        ("LocalScript", {"Name": "ClientFX", "Source": fx}, 5),
    ]

open("place_bin_full.rbxl", "wb").write(build_rbxl(tree_full()))
open("place_bin_min.rbxl", "wb").write(build_rbxl([("Workspace", {"Name": "Workspace"}, -1)]))

# ---------- Studio-like XML ----------
def esc_cdata(s):
    return "<![CDATA[" + s + "]]>"

n = [0]
def ref():
    n[0] += 1
    return "RBX%032X" % n[0]

def item(cls, name, inner="", extra=""):
    return ('<Item class="%s" referent="%s">\n<Properties>\n<string name="Name">%s</string>\n%s</Properties>\n%s</Item>\n'
            % (cls, ref(), name, extra, inner))

def script_item(cls, name, src):
    return item(cls, name, "", '<ProtectedString name="Source">%s</ProtectedString>\n' % esc_cdata(src))

body = ""
body += item("Workspace", "Workspace",
             item("Camera", "Camera") + item("Terrain", "Terrain"))
body += item("Players", "Players")
body += item("Lighting", "Lighting")
body += item("ReplicatedStorage", "ReplicatedStorage")
body += item("ServerScriptService", "ServerScriptService", script_item("Script", "WorldBuilder", world))
body += item("ServerStorage", "ServerStorage")
body += item("StarterGui", "StarterGui")
body += item("StarterPack", "StarterPack")
body += item("StarterPlayer", "StarterPlayer",
             item("StarterPlayerScripts", "StarterPlayerScripts", script_item("LocalScript", "ClientFX", fx)))
body += item("SoundService", "SoundService")

xml = ('<roblox xmlns:xmime="http://www.w3.org/2005/05/xmlmime" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
       'xsi:noNamespaceSchemaLocation="http://www.roblox.com/roblox.xsd" version="4">\n'
       '<Meta name="ExplicitAutoJoints">true</Meta>\n<External>null</External>\n<External>nil</External>\n'
       + body + '</roblox>\n')
open("place_xml_full.rbxlx", "w", encoding="utf-8", newline="\n").write(xml)
ET.fromstring(xml)
print("built: place_bin_full.rbxl place_bin_min.rbxl place_xml_full.rbxlx")
