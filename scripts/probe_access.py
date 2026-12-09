"""What each corpus this project needs answers to an unauthenticated request, today.

`docs/BLOCKED.md` says what stops each registered gate. Until D092 those statements were
prose: one of them (that EPIC-KITCHENS-100 needs an institutional email) had been false
since at least D091 and nothing would have noticed. This asks each host and writes down
what it said, with the time, so the blocker is something a reader can re-run.

    python3 scripts/probe_access.py            # writes results/access_probe.json

No token is read from the environment and none is sent. Nothing is downloaded: every
request is a HEAD, or a GET closed after the status line. A network failure is recorded
as one, never as a blocked corpus.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402

import measure_epic_instrument as mei  # noqa: E402

OUT = ROOT / "results" / "access_probe.json"
TIMEOUT_S = 30

FACTORY_REPO = "builddotai/Egocentric-10K"
FACTORY_REV = "3e5f87c88c54ce8343865d8e2a8c171f18385a05"
FACTORY_SHARD = "factory_001/workers/worker_001/factory001_worker001_part00.tar"
SHARD_IN_WORDS = "<the first .tar shard in the repository's sorted file listing>"
# The first video of the 2018 deposit's training directory; chosen by position, not drawn.
EPIC_VIDEO = "P01_01"
EPIC_VIDEO_URL = f"{mei.HOST}/{mei.ORIGINAL}/videos/train/P01/{EPIC_VIDEO}.MP4"
TARGETS: tuple[tuple[str, str, str, str], ...] = (
    ("factory_corpus_shard", "HEAD",
     f"https://huggingface.co/datasets/{FACTORY_REPO}/resolve/{FACTORY_REV}/{FACTORY_SHARD}",
     "the first video shard of the corpus every registered claim is about (H1 to H5, the "
     "factory side of both controls), at the pilot's revision"),
    ("factory_corpus_card", "HEAD",
     f"https://huggingface.co/datasets/{FACTORY_REPO}/resolve/{FACTORY_REV}/README.md",
     "the same corpus's dataset card, which a gated repository still serves; it shows the "
     "refusal above is the gate and not the network"),
    ("ego4d_licence", "HEAD", "https://ego4ddataset.com/ego4d-license/",
     "where the Ego4D licence is accepted; the videos are served only to credentials "
     "issued after acceptance (NC-dc's control side)"),
    ("epic_video", "HEAD", EPIC_VIDEO_URL,
     "one EPIC-KITCHENS-100 video at the University of Bristol repository (NC-f's "
     "control side)"),
    ("epic_detections", "HEAD", mei.detection_url(EPIC_VIDEO),
     "the hosted hand-object detections for that video"),
)

Fetch = Callable[[str, str], tuple[int | None, dict[str, str], str | None]]


def _request(method: str, url: str) -> tuple[int | None, dict[str, str], str | None]:
    request = urllib.request.Request(url, method=method,
                                     headers={"User-Agent": "cyclegraph-access-probe"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.status, dict(response.headers.items()), None
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers.items()), None
    except (urllib.error.URLError, OSError) as error:
        return None, {}, f"{type(error).__name__}: {error}"


def reading(status: int | None) -> str:
    """Three words and no more: what an anonymous reader can do with this URL."""
    if status is None:
        return "unreachable"
    if 200 <= status < 300:
        return "served"
    if status in (401, 403):
        return "refused"
    return "other"


def probe(fetch: Fetch = _request) -> dict[str, object]:
    targets: dict[str, object] = {}
    for name, method, url, what in TARGETS:
        status, headers, error = fetch(method, url)
        lowered = {k.lower(): v for k, v in headers.items()}
        # A shard's path names a factory and a worker, which no tracked result may carry
        # (rule 3). The request is made to the real path; the record says which one in words.
        entry: dict[str, object] = {"what": what, "method": method,
                                    "url": url.replace(FACTORY_SHARD, SHARD_IN_WORDS),
                                    "http_status": status, "reading": reading(status)}
        if error is not None:
            entry["error"] = error
        for header in ("x-error-code", "x-error-message", "content-length"):
            if header in lowered:
                entry[header] = lowered[header]
        targets[name] = entry
    return {
        "what_this_is": "The HTTP status each corpus host returned to one unauthenticated "
                        "request (docs/DECISIONS.md D092). A status is evidence about "
                        "access on the day it was read and about nothing else.",
        "probed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "token_sent": False,
        "targets": targets,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)
    record = probe()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out, json.dumps(record, indent=2) + "\n")
    targets = record["targets"]
    assert isinstance(targets, dict)
    for name, entry in targets.items():
        print(f"  {name}: {entry['reading']} (HTTP {entry['http_status']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
