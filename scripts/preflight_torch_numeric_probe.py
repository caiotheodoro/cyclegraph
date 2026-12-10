"""Separate-process torch numerical preflight, before any expensive measurement work.

Why a separate process: importing torch loads MKL/oneDNN/OpenMP into the caller, and the
measurement's non-torch NumPy/OpenCV probes are cleaner if that import never happens in the
measurement process before them. Why before the sweep: the D117 hosted failure spent the
whole Farneback sweep before the torch probe inside the RAFT loader refused, because torch
verification was coupled to RAFT weight loading. This preflight verifies the canonical torch
probe contract early, downloads no RAFT weights, and prints a machine-readable diagnostic
record with per-component probe hashes and the sanitized host fingerprint so a failure is
attributable to a numerical failure class and a host, not two opaque digests.

Exit 0 means the canonical torch probes match the committed contract on this host. It is a
tripwire pass, never proof of full RAFT bitwise portability.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from canonical_numeric_probes import (  # noqa: E402
    ProbeContractError,
    enforce_torch_probe_settings,
    torch_component_diagnostics,
    verify_torch_probes,
)
from artifact_io import atomic_write_text  # noqa: E402
from host_fingerprint import host_fingerprint  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None,
                        help="write the diagnostic record here as well as stdout")
    parser.add_argument("--fingerprint-out", default=None,
                        help="write only the sanitized host fingerprint here")
    args = parser.parse_args(argv)
    record: dict[str, object] = {
        "schema_version": 1,
        "what_this_is": (
            "Torch numerical preflight before measurement work: canonical probe verdict, "
            "per-component diagnostic hashes and the sanitized host fingerprint. A pass is a "
            "tripwire pass, not proof of full RAFT bitwise portability."),
        "host_fingerprint": host_fingerprint(),
    }
    try:
        import torch
    except ImportError:
        record["verdict"] = "fail"
        record["failure"] = "torch is not importable in the preflight process"
        print(json.dumps(record, indent=1, sort_keys=True))
        return 1
    record["torch_version"] = str(torch.__version__)
    try:
        # Settings first: reduction order can follow thread count, so the diagnostic
        # component hashes are only meaningful under the canonical torch runtime.
        enforce_torch_probe_settings(torch)
        record["torch_component_diagnostics"] = torch_component_diagnostics(torch)
        manifest = verify_torch_probes(torch, ROOT)
    except ProbeContractError as exc:
        record["verdict"] = "fail"
        record["failure"] = str(exc)
    except Exception as exc:  # a preflight crash is failure, never a pass
        record["verdict"] = "fail"
        record["failure"] = f"preflight error (fail-closed): {exc!r}"
    else:
        record["verdict"] = "pass"
        record["contract_sha256"] = manifest.get("contract_sha256")
    payload = json.dumps(record, indent=1, sort_keys=True) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(out_path, payload)
    if args.fingerprint_out:
        fingerprint_path = Path(args.fingerprint_out)
        fingerprint_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(fingerprint_path,
                          json.dumps(record["host_fingerprint"], indent=1, sort_keys=True) + "\n")
    # stdout stays compact: the verdict line, not the whole record.
    print(json.dumps({"verdict": record["verdict"],
                      "failure": record.get("failure"),
                      "torch_version": record["torch_version"]}, sort_keys=True))
    return 0 if record["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
