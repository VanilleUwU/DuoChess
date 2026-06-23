"""
Lädt die aktuell stärkste Stockfish-Engine für Windows herunter und entpackt sie.

Standard: Stockfish-Build für modern x86-64 (AVX2) von official Stockfish GitHub Releases.
Falls AVX2 nicht unterstützt wird, falle auf eine ältere/basline Version zurück.
"""
import os
import sys
import json
import zipfile
import argparse
import requests

ENGINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine")
GITHUB_API = "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"


def supports_avx2() -> bool:
    try:
        import cpuinfo  # type: ignore
        info = cpuinfo.get_cpu_info()
        flags = info.get("flags", [])
        return "avx2" in flags
    except Exception:
        # Konservative Annahme: moderner PC unterstützt AVX2
        return True


def latest_release_assets() -> list:
    print("Frage GitHub API nach neuestem Stockfish-Release ab...")
    headers = {"Accept": "application/vnd.github+json"}
    r = requests.get(GITHUB_API, headers=headers, timeout=30)
    r.raise_for_status()
    data = r.json()
    return data.get("assets", [])


def pick_asset(assets: list, prefer_avx2: bool):
    """Wähle das passende Windows-Binary aus den Release-Assets."""
    candidates = []
    for a in assets:
        name = a["name"].lower()
        if name.endswith(".zip") and ("windows" in name or "win" in name):
            if "x86-64" in name or "x64" in name:
                candidates.append(a)

    if not candidates:
        for a in assets:
            name = a["name"].lower()
            if name.endswith(".zip") and ("windows" in name or "win" in name):
                candidates.append(a)

    if not candidates:
        raise RuntimeError("Keine Windows-ZIP im neuesten Release gefunden.")

    preference = ["avx2", "bmi2", "sse41-popcnt", "x86-64", "x64"]
    if not prefer_avx2:
        preference = ["x86-64", "x64", "sse41-popcnt", "bmi2", "avx2"]

    for pref in preference:
        for a in candidates:
            if pref in a["name"].lower():
                return a
    return candidates[0]


def download_and_extract(asset: dict) -> str:
    os.makedirs(ENGINE_DIR, exist_ok=True)
    url = asset["browser_download_url"]
    name = asset["name"]
    zip_path = os.path.join(ENGINE_DIR, name)
    print(f"Lade herunter: {url}")
    print(f"Speichere nach: {zip_path}")
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        done = 0
        with open(zip_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 16):
                if chunk:
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        pct = done * 100 / total
                        sys.stdout.write(f"\r  {done/1e6:.1f} / {total/1e6:.1f} MB ({pct:.1f}%)")
                        sys.stdout.flush()
    print()
    print(f"Entpacke {zip_path} ...")
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(ENGINE_DIR)
    os.remove(zip_path)

    exe_path = None
    for root, _dirs, files in os.walk(ENGINE_DIR):
        for fn in files:
            if fn.lower().startswith("stockfish") and fn.lower().endswith(".exe"):
                exe_path = os.path.join(root, fn)
                break
        if exe_path:
            break
    if not exe_path:
        raise RuntimeError("Stockfish .exe nach Entpacken nicht gefunden.")
    return exe_path


def main():
    parser = argparse.ArgumentParser(description="Stockfish Engine Downloader")
    parser.add_argument("--no-avx2", action="store_true", help="AVX2-Build vermeiden")
    args = parser.parse_args()

    prefer_avx2 = not args.no_avx2 and supports_avx2()
    print(f"Bevorzugter Build: {'AVX2' if prefer_avx2 else 'nicht-AVX2'}")

    assets = latest_release_assets()
    asset = pick_asset(assets, prefer_avx2)
    print(f"Gewählter Asset: {asset['name']}")
    exe = download_and_extract(asset)

    cfg = os.path.join(ENGINE_DIR, "engine_path.json")
    with open(cfg, "w") as f:
        json.dump({"stockfish_path": exe}, f, indent=2)
    print(f"Fertig. Engine-Pfad: {exe}")
    print(f"Pfad gespeichert in: {cfg}")


if __name__ == "__main__":
    main()