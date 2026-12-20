"""Pipe private frozen models directly into a GitHub Actions repository secret."""
import base64
import gzip
import json
from pathlib import Path
import sys

from build_site import NAMES

if __name__ == "__main__":
    if sys.stdout.isatty():
        raise SystemExit("Use a pipe to gh secret set SQ_MODELS")
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "research")
    models = {k: json.loads((root / f"trial-{k}" / "report.json").read_text())["model"]
              for k in NAMES}
    payload = gzip.compress(json.dumps(models).encode(), mtime=0)
    sys.stdout.write(base64.b64encode(payload).decode())
