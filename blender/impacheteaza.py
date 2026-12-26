# Transformă randările în imaginile jocului:  python blender/impacheteaza.py <folder_randari> assets
import sys, os, json, glob
from PIL import Image
a, b = sys.argv[1:3]; os.makedirs(b, exist_ok=True); m = json.load(open(f"{a}/meta.json")); m["crop"] = {}; W, H = m["w"], m["h"]
for f in sorted(glob.glob(f"{a}/*.png")):
    n = os.path.basename(f)[:-4]; im = Image.open(f); q = dict(quality=88, method=6)
    if n == "adancime":
        im = im.convert("RGBA"); k = Image.new("RGBA", im.size, (0, 0, 0, 255)); k.alpha_composite(im); im = k.convert("L").convert("RGB"); q = dict(quality=92, method=6)
    elif n.startswith(("beteala", "fire")):
        im = im.convert("RGBA"); x0, y0, x1, y1 = im.getchannel("A").point(lambda v: 255 * (v > 8)).getbbox(); x0, y0, x1, y1 = max(0, x0 - 6), max(0, y0 - 6), min(im.width, x1 + 6), min(im.height, y1 + 6)
        s = W / im.width; m["crop"][n] = [x0 * s, y0 * s, (x1 - x0) * s, (y1 - y0) * s]; im = im.crop((x0, y0, x1, y1))
    elif n.startswith(("baza", "lumina")): im = im.convert("RGB")
    im.save(f"{b}/{n}.webp", **q)
json.dump(m, open(f"{b}/meta.json", "w"), separators=(",", ":"))
