"""Download ERCOT's monthly Generation Interconnection Status (GIS) reports.

Public ERCOT MIS report type 15933, no login. Raw files go to data/raw (gitignored).
"""
import hashlib, json, re, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
LIST_URL = ("https://www.ercot.com/misapp/GetReports.do?reportTypeId=15933"
            "&reportTitle=GIS%20Report&showHTMLView=&mimicKey")
DL = "https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId={}"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ercot-queue-check research script"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def listing():
    html = get(LIST_URL).decode("utf-8", "replace")
    out = []
    for row in re.findall(r"<tr.*?</tr>", html, re.S):
        name = re.search(r"RPT\.00015933\.[^<\s&]+\.xlsx", row)
        doc = re.search(r"doclookupId=(\d+)", row)
        if name and doc and "GIS_Report" in name.group(0):
            out.append((name.group(0), doc.group(1)))
    return out


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    files = listing()
    manifest = []
    for name, doc in files:
        p = RAW / name
        if not p.exists():
            p.write_bytes(get(DL.format(doc)))
            time.sleep(0.5)
        manifest.append({"file": name, "doclookupId": doc,
                         "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    (ROOT / "results" / "fetch_manifest.json").write_text(json.dumps(
        {"fetched": time.strftime("%Y-%m-%d"), "n_files": len(manifest), "files": manifest}, indent=1))
    print(f"{len(manifest)} GIS report files in {RAW}")


if __name__ == "__main__":
    sys.exit(main())
