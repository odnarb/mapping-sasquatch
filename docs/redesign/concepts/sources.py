"""Fetch a fixed extent of Mapzen elevation data plus open typefaces for the concept boards."""
from pathlib import Path
from urllib.request import urlopen
import time

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[2] / "tmp/olympic-relief"
FONTS = HERE / "fonts"

def get(url, file):
    if file.exists():
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    for i in range(3):
        try:
            with urlopen(url, timeout=18) as response:
                blob=response.read()
                if file.suffix==".png" and not blob.startswith(b"\x89PNG"):
                    raise ValueError(url)
                if file.suffix==".woff2" and not blob.startswith(b"wOF2"):
                    raise ValueError(url)
                file.write_bytes(blob)
                return
        except OSError as err:
            print(file.name,err,flush=True)
            time.sleep(1+i)
    raise RuntimeError(url)

if __name__ == '__main__':
    for x in range(77,84):
        for y in range(176,182):
            get(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/9/{x}/{y}.png", CACHE/f"{x}-{y}.png")
        print(x,flush=True)
    for slug, folder, style in [
        ("dm-sans","dmsans","wght"), ("newsreader","newsreader","wght"),
        ("barlow-condensed","barlowcondensed","700"), ("ibm-plex-mono","ibmplexmono","500")
    ]:
        var = not style.isdigit()
        pack = "fontsource-variable" if var else "fontsource"
        name = f"{slug}-latin-{style}-normal.woff2"
        get(f"https://cdn.jsdelivr.net/npm/@{pack}/{slug}/files/{name}", FONTS/name)
        get(f"https://raw.githubusercontent.com/google/fonts/main/ofl/{folder}/OFL.txt", FONTS/(slug+"-OFL.txt"))
        print(slug,flush=True)
