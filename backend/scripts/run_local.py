"""Run tonight's frost scan locally against the live Open-Meteo forecast.

    python backend/scripts/run_local.py            # all seed farmers
    python backend/scripts/run_local.py --json     # raw JSON output
    python backend/scripts/run_local.py --night demo         # replay last winter's frost night
    python backend/scripts/run_local.py --night 2026-01-11   # any past night
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

from paala.scan import parse_night, scan_all  # noqa: E402

farmers = json.loads((ROOT / "data" / "seed_farmers.json").read_text(encoding="utf-8"))
night = sys.argv[sys.argv.index("--night") + 1] if "--night" in sys.argv else None
results = scan_all(farmers, parse_night(night))

if "--json" in sys.argv:
    print(json.dumps(results, ensure_ascii=False, indent=2))
    sys.exit()

by_id = {f["farmer_id"]: f for f in farmers}
for r in results:
    f = by_id[r["farmer_id"]]
    if "error" in r:
        print(f"[ERROR] {f['village']}: {r['error']}\n")
        continue
    k, c = r["risk"], r["risk"]["coldest"]
    print(f"[{k['level']:7}] score {k['score']:3}  {f['village']} - {k['crop_en']} ({k['stage']})")
    print(f"          coldest {c['time'][11:16]}  air {c['air_c']}°C  canopy~{c['canopy_c']}°C  "
          f"critical {k['critical_c']}°C  factors={','.join(c['factors'])}")
    print(f"          {r['advice']['text']}\n")
