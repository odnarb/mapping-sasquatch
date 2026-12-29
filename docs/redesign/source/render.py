"""Make standalone previews from tpl/ into preview/ and screenshot them with headless Chrome.

PNGs go to docs/redesign/ (one level up) with the numbered names used there.
Usage: python render.py [name-filter ...]     e.g. python render.py Mobile
Set CHROME to your Chrome/Chromium executable if it is not at the Windows default.
"""
import os, re, json, subprocess, sys

OUT = os.path.dirname(os.path.abspath(__file__))
PNG_DIR = os.path.dirname(OUT)
CHROME = os.environ.get('CHROME', r'C:/Program Files/Google/Chrome/Application/chrome.exe')
PNG_NAMES = {
    'Main.dc.html': '01-desktop-explore.png',
    'Desktop-Report.dc.html': '02-desktop-report.png',
    'Desktop-Filters.dc.html': '03-desktop-filters.png',
    'Mobile-Explore.dc.html': '04-mobile-explore.png',
    'Mobile-Report.dc.html': '05-mobile-report.png',
    'Mobile-Filters.dc.html': '06-mobile-filters.png',
    'Mobile-List.dc.html': '07-mobile-list.png',
    'Pins-and-markers.dc.html': '08-pins-and-markers.png',
    'Foundations.dc.html': '09-foundations.png',
}
boards = json.load(open(os.path.join(OUT, 'boards.json')))['boards']
only = sys.argv[1:]
scale = 2
os.makedirs(os.path.join(OUT, 'preview'), exist_ok=True)
for name, (title, w, h) in boards.items():
    if only and not any(o in name for o in only):
        continue
    src = open(os.path.join(OUT, 'tpl', name), encoding='utf-8').read()
    src = re.sub(r'@@([\w.-]+)@@', r'../assets/\1', src)
    src = src.replace('<script src="./support.js"></script>', '')
    prev = os.path.join(OUT, 'preview', name.replace('.dc.html', '.html'))
    open(prev, 'w', encoding='utf-8', newline='\n').write(src)
    png = os.path.join(PNG_DIR, PNG_NAMES.get(name, name.replace('.dc.html', '.png')))
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', f'--force-device-scale-factor={scale}',
                    '--virtual-time-budget=8000', f'--screenshot={png}', f'--window-size={w},{h}',
                    'file:///' + prev.replace('\\', '/')], capture_output=True)
    print(name, '->', os.path.basename(png), os.path.getsize(png) if os.path.exists(png) else 'MISSING')
