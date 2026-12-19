"""Build and exercise visual-diff with two local browser renders."""
from pathlib import Path
import os
import shutil
import subprocess
import glob
import tempfile
import sys
import time

out = Path("results").resolve()
out.mkdir(exist_ok=True)
binary = out / ("visual-diff.exe" if os.name == "nt" else "visual-diff")
subprocess.run(["go", "test", "./..."], check=True)
subprocess.run(["go", "build", "-trimpath", "-buildvcs=false", "-o", str(binary), "."], check=True)

browsers = ["google-chrome", "chromium", "chrome", "msedge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
browser = os.environ.get("BROWSER")
if browser and any(c in browser for c in "*?["):
    browser = next(iter(glob.glob(browser, recursive=True)), None)
if not browser:
    browser = next((shutil.which(name) for name in browsers if shutil.which(name)), None)
if not browser:
    candidates = []
    for pattern in ("**/chrome", "**/chrome.exe", "**/Chromium", "**/msedge.exe"):
        candidates += glob.glob(str(Path.home() / ".cache" / "ms-playwright" / pattern), recursive=True)
    browser = next((p for p in candidates if os.access(p, os.X_OK)), None)
if not browser:
    raise SystemExit("Install Chrome, Chromium or Edge to render fixtures")
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    server = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "--bind", "127.0.0.1"],
                              cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    try:
        for name, x in [("before", 64), ("after", 96)]:
            page = root / (name + ".html")
            page.write_text(f"""<!doctype html><style>
            body {{margin:0;background:#131f37}}
            div {{position:absolute;top:48px;left:{x}px;width:128px;height:96px;background:#48dfb8}}
            </style><div></div>""", encoding="utf-8")
            subprocess.run([browser, "--headless", "--disable-gpu", "--no-first-run",
                            "--no-default-browser-check", "--disable-background-networking",
                            "--no-sandbox", "--force-device-scale-factor=1", "--window-size=640,480",
                            f"--user-data-dir={root / name}", f"--screenshot={out / (name + '.png')}",
                            f"http://127.0.0.1:8765/{name}.html"], check=True, timeout=90)
    finally:
        server.terminate()
        server.wait(timeout=10)
for name, count in [("before", 0), ("after", 6144)]:
    result = subprocess.run([str(binary), "before.png", name + ".png", name + "-diff.png"],
                            cwd=out, capture_output=True, text=True, timeout=30)
    if result.returncode != int(count > 0) or result.stdout.strip() != f"{count} pixels changed":
        raise SystemExit(f"Unexpected comparison for {name}: {result}")
    print(name, result.stdout.strip())
