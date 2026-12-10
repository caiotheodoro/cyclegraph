"""Separate-process torch numerical preflight, before any expensive measurement work.

Why a separate process: importing torch loads MKL/oneDNN/OpenMP into the caller, and the
measurement's non-torch NumPy/OpenCV probes are cleaner if that import never happens in the
measurement process before them. Why before the sweep: the D117 hosted failure spent the
whole Farneback sweep before the torch probe inside the RAFT loader refused, because torch
verification was coupled to RAFT weight loading. This preflight verifies the canonical torch
probe contract early, downloads no RAFT weights, and prints a machine-readable diagnostic
record with per-component probe hashes and the sanitized host fingerprint so a failure is
attributable to a numerical failure class and a host, not two opaque digests.

Default exit 0 means the canonical torch probes match the committed contract on this host; that
is the byte-reproduction/provenance mode. `--semantic-diagnostic` is the separate scientific
replication preflight: exit 0 means every runtime control and fixed-probe structural control
passed, while a well-formed numerical output-hash mismatch may be recorded as
`proceed-with-exact-mismatch` provenance. Neither mode is proof of full RAFT bitwise portability.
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
    diagnostic_torch_probes,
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
    parser.add_argument("--semantic-diagnostic", action="store_true",
                        help="semantic-replication mode: exact numerical output-hash mismatch is "
                             "recorded as provenance and does not abort, while import, crash, "
                             "runtime-control, probe-shape and fixed-input failures still fail closed")
    args = parser.parse_args(argv)
    record: dict[str, object] = {
        "schema_version": 1,
        "what_this_is": (
            "Torch numerical preflight before measurement work: canonical probe verdict, "
            "per-component diagnostic hashes and the sanitized host fingerprint. A pass is a "
            "tripwire pass, not proof of full RAFT bitwise portability; "
            "proceed-with-exact-mismatch is semantic diagnostic provenance, never an exact pass."),
        "host_fingerprint": host_fingerprint(),
    }
    try:
        import torch
    except ImportError:
        record["verdict"] = "fail"
        record["failure"] = "torch is not importable in the preflight process"
        payload = json.dumps(record, indent=1, sort_keys=True) + "\n"
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(out_path, payload)
        print(json.dumps({"verdict": record["verdict"],
                          "failure": record.get("failure"),
                          "torch_version": None}, sort_keys=True))
        return 1
    record["torch_version"] = str(torch.__version__)
    try:
        # Settings first: reduction order can follow thread count, so the diagnostic
        # component hashes are only meaningful under the canonical torch runtime.
        enforce_torch_probe_settings(torch)
        record["torch_component_diagnostics"] = torch_component_diagnostics(torch)
        output_hash_mismatches: list[dict[str, object]] = []
        if args.semantic_diagnostic:
            manifest, output_hash_mismatches = diagnostic_torch_probes(torch, ROOT)
        else:
            # Default remains the byte-reproduction/provenance lane: any exact-contract
            # difference, including one numerical output hash, is fail-closed.
            manifest = verify_torch_probes(torch, ROOT)
    except ProbeContractError as exc:
        record["verdict"] = "fail"
        record["failure"] = str(exc)
    except Exception as exc:  # a preflight crash is failure, never a pass
        record["verdict"] = "fail"
        record["failure"] = f"preflight error (fail-closed): {exc!r}"
    else:
        exact_match = not output_hash_mismatches
        record["contract_sha256"] = manifest.get("contract_sha256")
        record["torch_probe_manifest"] = manifest
        record["exact_contract"] = {
            "match": exact_match,
            "mode": "semantic-diagnostic" if args.semantic_diagnostic else "exact-byte-provenance",
            "numerical_output_hash_mismatches": output_hash_mismatches,
            "what_this_is": (
                "Exact fixed-probe contract provenance. In semantic-diagnostic mode only a "
                "well-formed numerical output_sha256 mismatch may be diagnostic; fixed input "
                "bytes, probe membership, shape, dtype, byte length, settings and schemas are "
                "still fail-closed controls. A mismatch is never called an exact pass."),
        }
        if args.semantic_diagnostic and not exact_match:
            record["verdict"] = "proceed-with-exact-mismatch"
        else:
            record["verdict"] = "pass"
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
    return 0 if record["verdict"] in ("pass", "proceed-with-exact-mismatch") else 1


if __name__ == "__main__":
    raise SystemExit(main())
