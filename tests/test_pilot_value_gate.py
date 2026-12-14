"""The tracked-tree pilot-value gate (`scripts/validate.py`, `docs/DECISIONS.md` D084).

`tests/test_release_leakage.py` holds the release trees to "no pilot value". This holds the
repository itself: nothing new, and nothing on the allowlist without a decision behind it.
"""

from __future__ import annotations

import hashlib
import time
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate  # noqa: E402

from tests import test_release_leakage as release  # noqa: E402


def test_d197_repairs_close_d196_verification_findings() -> None:
    # YAML anchors tolerate comments, blank lines, and tags on the multiline scalar line.
    for document in (
            "a: &p # comment\n  pairs_per_s\n*p: 1\n",
            "a: &p !!str # comment\n  pairs_per_s\n*p: 1\n",
            "a: &p\n  !!str pairs_per_s\n*p: 1\n",
            "a: &p\n  # comment\n  pairs_per_s\n*p: 1\n",
            "a: &p\n\n  pairs_per_s\n*p: 1\n"):
        assert validate.pilot_hits("x.yaml", document.encode()), document
    # Browsers drop invalid multi-keyword display declarations at parse time, so they
    # cannot override an earlier valid display:none.
    for invalid in ("block inline", "inline block", "block block", "flex grid"):
        payload = f'7.<span style="display:none; display:{invalid}">x</span>568'
        assert validate.pilot_hits("docs/X.md", payload.encode()), invalid
    # Valid multi-keyword display spellings still cascade to visible.
    for valid in ("inline flow", "block flex", "block flow list-item"):
        payload = f'7.<span style="display:none; display:{valid}">x</span>568'
        assert not validate.pilot_hits("docs/X.md", payload.encode()), valid
    # Form feed is HTML whitespace in tag attribute lexing.
    assert validate.pilot_hits("docs/X.md", b"7.<span\fhidden>x</span>568")
    assert validate.pilot_hits("docs/X.md", b'7.<span\fstyle="display:none">x</span>568')
    # A newline inside a CSS string tokenizes as a bad string: the declaration is dropped
    # and following declarations still apply, exactly as browsers parse it.
    assert validate.pilot_hits("docs/X.md", b"7.<span style=\"content:'abc\n;display:none\">x</span>568")
    # Implicit end tags close hidden list/definition items before their siblings.
    for html in ("<ul><li hidden>secret<li>7.568</ul>",
                 "<dl><dt hidden>secret<dt>7.568</dl>",
                 "<dl><dd hidden>secret<dd>7.568</dl>",
                 "<ul><li hidden>secret</li><li>7.568</ul>"):
        assert validate.pilot_hits("docs/X.md", html.encode()), html
    # Markdown code spans and fenced/indented code are literal visible text: markup bytes
    # inside them are not interpreted, so pilot figures inside remain in the scan.
    assert validate.pilot_hits("docs/X.md", b"`<span hidden>7.568</span>`")
    assert validate.pilot_hits("docs/X.md", b"```\n<span hidden>7.568</span>\n```\n")
    assert validate.pilot_hits("docs/X.md", b"~~~\n7.568\n~~~\n")
    assert validate.pilot_hits("docs/X.md", b"para\n\n    7.568\n")
    assert not validate.pilot_hits("docs/X.md", b"<span hidden>7.568</span>")
    # Data formats never render as markup: pseudo-HTML inside one string value must not
    # erase neighboring keys or values from the scan.
    assert validate.pilot_hits(
        "x.json",
        b'{"a":"<span hidden>", "pairs_per_s":1, "b":"</span>"}')
    assert validate.pilot_hits(
        "x.yaml",
        'a: "<span hidden>"\npairs_per_s: 1\nb: "</span>"\n'.encode())
    assert validate.pilot_hits("x.csv", b"pairs_per_s,x\n1,2\n")
    assert validate.pilot_hits("x.json", b'{"pairs_per_s": 1}')
    # Browser tree construction closes or foster-parents content out of hidden elements.
    for html in ("<a hidden>secret<a>7.568</a>",
                 "<nobr hidden>secret<nobr>7.568</nobr>",
                 "<button hidden>secret<button>7.568</button>",
                 "<select hidden>secret<select>7.568</select>tail",
                 "<table hidden>secret<table><tr><td>7.568</td></tr></table>tail",
                 "<table hidden>7.568<tr><td>x</td></tr></table>",
                 "<ul><li hidden>secret<div><li>7.568</ul>",
                 "<dl><dt hidden>secret<div><dt>7.568</dl>",
                 "<table><tr><td hidden>secret<div><td>7.568</table>"):
        assert validate.pilot_hits("docs/X.md", html.encode()), html
    # Nested same-name select/table closes the outer element outside cells; a table
    # legally nested inside a cell stays hidden.
    assert validate.pilot_hits(
        "docs/X.md",
        b"<select hidden><option>x</option><select><option>7.568</option></select>tail")
    assert validate.pilot_hits(
        "docs/X.md",
        b"<table hidden><tr><td>x</td></tr><table><tr><td>7.568</td></tr></table>tail")
    assert not validate.pilot_hits(
        "docs/X.md",
        b"<table hidden><tr><td>x<table><tr><td>7.568</td></tr></table></td></tr></table>")
    # Void elements never block implicit sibling closure.
    assert validate.pilot_hits("docs/X.md", b"<ul><li hidden>secret<hr><li>7.568</ul>")
    assert validate.pilot_hits("docs/X.md", b"<ul><li hidden>secret<img src=x><li>7.568</ul>")
    # A visibility override is found depth-aware past an early nested close.
    assert validate.pilot_hits(
        "docs/X.md",
        b'<span style="visibility:hidden"><span>x</span>'
        b'<span style="visibility:visible">7.568</span></span>')
    assert validate.pilot_hits(
        "docs/X.md",
        b'<div style="visibility:hidden"><div>x</div>'
        b'<span style="visibility:visible">7.568</span></div>')
    assert not validate.pilot_hits("docs/X.md", b'<span style="visibility:hidden">7.568</span>')
    # inline-table is a valid display keyword and overrides display:none.
    assert validate.pilot_hits(
        "docs/X.md", b'<span style="display:none; display:inline-table">7.568</span>')
    assert not validate.pilot_hits("docs/X.md", b'<span style="display:none">7.568</span>')
    # Tagged anchors and CRLF continuations decode to the exact pilot key.
    assert validate.pilot_hits("d.yaml", 'a: &p !!str "pairs_per_s"\n*p: 1\n'.encode())
    assert validate.pilot_hits("d.yaml", "a: &p 'pairs_per_s'\n*p: 1\n".encode())
    assert validate.pilot_hits("d.yaml", "a: &p !!str 'pairs_per_s'\n*p: 1\n".encode())
    assert validate.pilot_hits("d.yaml", 'a: &p !!str >-\n  pairs_per_s\n*p: 1\n'.encode())
    assert validate.pilot_hits(
        "d.yaml", 'a: &p "pairs_\\\r\n  per_s"\r\n*p: 1\r\n'.encode())
    # Entity-encoded pseudo-tags never form markup structure: `&lt;span hidden&gt;`
    # renders as literal visible text in a browser.
    assert validate.pilot_hits("docs/X.md", b"&lt;span hidden&gt;7.568&lt;/span&gt;")
    assert validate.pilot_hits("docs/X.md", b"7&#46;568")
    assert not validate.pilot_hits("docs/X.md", b"<span hidden>7&#46;568</span>")
    # CSS comments split identifiers rather than joining them, so comment-split
    # hiding declarations are invalid and the content stays visible.
    assert validate.pilot_hits("docs/X.md", b'<span style="display:n/**/one">7.568</span>')
    assert validate.pilot_hits("docs/X.md", b'<span style="displ/**/ay:none">7.568</span>')
    assert validate.pilot_hits("docs/X.md", b'<span style="display:no/**/ne">7.568</span>')
    assert not validate.pilot_hits("docs/X.md", b'<span style="display:/**/none">7.568</span>')
    # Markdown autolinks render their URI as visible link text.
    assert validate.pilot_hits("docs/X.md", b"<https://x/7.568>")
    # Images are formatting structure: alt bytes cannot break or carry scan content,
    # and the destination stays invisible.
    assert not validate.pilot_hits("docs/X.md", b"![7.568](img.png)")
    assert not validate.pilot_hits("docs/X.md", b"![alt](7.568.png)")
    # The boolean hidden attribute is user-agent `display:none`: a valid inline display
    # value overrides it in a browser, while invalid or absent display leaves it hidden.
    assert validate.pilot_hits(
        "docs/X.md", b'<span hidden style="display:block">7.568</span>')
    assert not validate.pilot_hits("docs/X.md", b"<span hidden>7.568</span>")
    assert not validate.pilot_hits(
        "docs/X.md", b'<span hidden style="display:bogus">7.568</span>')
    assert not validate.pilot_hits(
        "docs/X.md", b'<span hidden style="display:none">7.568</span>')
    # xmp/plaintext rawtext and textarea/title RCDATA content is literal visible text,
    # never live markup, and xmp/plaintext/listing break a hidden paragraph.
    assert validate.pilot_hits("docs/X.md", b"<xmp><span hidden>7.568</span></xmp>")
    assert validate.pilot_hits("docs/X.md", b"<plaintext><span hidden>7.568</span>")
    assert validate.pilot_hits(
        "docs/X.md", b"<p hidden>secret<xmp>7.568</xmp></p>")
    assert validate.pilot_hits(
        "docs/X.md", b"<p hidden>secret<plaintext>7.568</plaintext></p>")
    assert validate.pilot_hits(
        "docs/X.md", b"<p hidden>secret<listing>7.568</listing></p>")
    assert validate.pilot_hits(
        "docs/X.md", b"<textarea><span hidden>7.568</span></textarea>")
    # The boolean hidden attribute is HTML-only semantics: SVG/MathML foreign content
    # renders visible in a browser, while real CSS display still hides inside it.
    assert validate.pilot_hits(
        "docs/X.md", b'<svg hidden><text x="1" y="20">7.568</text></svg>')
    assert validate.pilot_hits("docs/X.md", b"<math hidden><mtext>7.568</mtext></math>")
    assert validate.pilot_hits(
        "docs/X.md",
        b"<svg><foreignObject hidden><div>7.568</div></foreignObject></svg>")
    assert not validate.pilot_hits(
        "docs/X.md", b'<svg style="display:none"><text>7.568</text></svg>')
    # Headings close sibling headings, table sections close sibling sections, and a
    # nested button implicitly closes the prior button inside hidden content.
    assert validate.pilot_hits("docs/X.md", b"<h1 hidden>secret<h2>7.568</h2>")
    assert validate.pilot_hits(
        "docs/X.md",
        b"<table><tbody hidden><tr><td>secret</td></tr>"
        b"<tbody><tr><td>7.568</td></tr></tbody></table>")
    assert validate.pilot_hits(
        "docs/X.md",
        b"<ul><li hidden>secret<button>a<button>b</button><li>7.568</ul>")
    # Rawtext ends only at a real end tag, never at a prefix of one.
    assert validate.pilot_hits(
        "docs/X.md", b"<xmp>aa</xmpx><span hidden>7.568</span></xmp>")
    # HTML character references in attribute values decode before CSS classification.
    assert validate.pilot_hits(
        "docs/X.md", b'7.<span style="display:&#110;one">x</span>568')
    # Simple backslash escapes decode to their character in CSS tokenization.
    assert validate.pilot_hits("docs/X.md", b'7.<span style="display:\\none">x</span>568')
    assert not validate.pilot_hits(
        "docs/X.md", b'<span style="display:\\6e\\6f\\6e\\65">7.568</span>')
    # Scheme-general and email Markdown autolinks contribute their visible label.
    assert validate.pilot_hits("docs/X.md", b"<ab:7.568>")
    assert validate.pilot_hits("docs/X.md", b"<a@7.568>")
    # Rawtext script/style elements never nest: the first matching end tag closes them.
    assert validate.pilot_hits("docs/X.md", b"<script>secret<script></script>7.568</script>")
    assert validate.pilot_hits("docs/X.md", b"<style>secret<style></style>7.568</style>")
    assert not validate.pilot_hits("docs/X.md", b"<script>7.568</script>")
    # Content genuinely inside cells, captions or options stays hidden.
    for hidden in ("<table hidden><tr><td>7.568</td></tr></table>",
                   "<table hidden><caption>7.568</caption></table>",
                   "<select hidden><option>7.568</option></select>"):
        assert not validate.pilot_hits("docs/X.md", hidden.encode()), hidden
    # YAML block-scalar and quoted-continuation anchors decode to the exact scalar.
    for document in (
            "a: &p >-\n  pairs_per_s\n*p: 1\n",
            "a: &p |-\n  pairs_per_s\n*p: 1\n",
            "a: &p |- # comment\n  pairs_per_s\n*p: 1\n",
            'a: &p "pairs_\\\n  per_s"\n*p: 1\n',
            'a: &p "pairs_per_s"\n*p: 1\n'):
        assert validate.pilot_hits("x.yaml", document.encode()), document
    # Plain-text, source and extensionless files are not markup-rendered either: pseudo-
    # markup bytes are literal content and must never erase or join the scan.
    assert validate.pilot_hits("x.txt", b"<span hidden>7.568</span>")
    assert validate.pilot_hits("x.py", b"<span hidden>7.568</span>")
    assert validate.pilot_hits("LICENSE", b"<span hidden>7.568</span>")
    assert validate.pilot_hits("x.tex", b"7.568")
    assert not validate.pilot_hits("x.txt", b"7.<span hidden>x</span>568")
    # Markdown and HTML surfaces keep the render model in both directions.
    assert validate.pilot_hits("docs/X.md", b"7.<span hidden>x</span>568")
    assert validate.pilot_hits("page.html", b"7.<span hidden>x</span>568")
    assert not validate.pilot_hits("docs/X.md", b"<span hidden>7.568</span>")


def test_the_tracked_tree_carries_no_pilot_value_outside_the_allowlist() -> None:
    assert validate.gate_no_pilot_value_in_tracked_tree() == []


def test_the_gate_can_fail() -> None:
    """A gate nobody has seen fail is not evidence."""
    assert validate.pilot_hits("results/new.json", b'{"clips_probed": 12}')
    assert validate.pilot_hits("results/new.json", b'{"arm": {"pairs_per_s": 3.1}}')
    assert validate.pilot_hits("results/new.json", b'{"truncation_missing_rate_per_pair": 0}')
    assert validate.pilot_hits("docs/NEW.md", b"it reached 676 px at 960x540")
    assert validate.pilot_hits("docs/NEW.md", b"measured on 120 pilot frames")
    assert validate.pilot_hits("results/second_probe.joblib", b"\x80\x04")


def test_a_field_name_without_a_value_is_not_a_leak() -> None:
    """The schema, the docs and the tests name these fields. Naming one is not publishing its
    value, and a gate that fired on the name would be switched off."""
    assert not validate.pilot_hits("CONTRACTS.md", b'"flow_null_rate": 0.013 in a schema example')
    assert not validate.pilot_hits("docs/X.md", b"`pairs_per_s` is withheld (D072)")
    assert not validate.pilot_hits("results/x.json", b'{"clears_null_ceiling": true}')
    assert not validate.pilot_hits("results/x.json", b'{"note": "clips_probed is withheld"}')
    assert not validate.pilot_hits("results/x.json", b'{"half_crossing_px": 28.676}')


def test_a_new_tracked_file_with_a_pilot_value_fails_the_gate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """End to end on a scratch tree: the same gate function, pointed at a repository that has
    one clean file, one allowed file and one new leak."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    old_bytes = b'{"clips_probed": 97}'
    (tmp_path / "results" / "old.json").write_bytes(old_bytes)
    (tmp_path / "results" / "clean.json").write_text('{"gain": 0.99}')
    old_sha = hashlib.sha256(old_bytes).hexdigest()
    (tmp_path / validate.PILOT_ALLOWLIST).write_text(
        f"results/old.json  D084  {old_sha}  already public\n")
    tracked = ["docs/DECISIONS.md", validate.PILOT_ALLOWLIST, "results/old.json", "results/clean.json"]
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(validate, "_tracked_files", lambda: (list(tracked), []))
    assert validate.gate_no_pilot_value_in_tracked_tree() == []

    (tmp_path / "results" / "new.json").write_text('{"clips_probed": 12}')
    tracked.append("results/new.json")
    failures = validate.gate_no_pilot_value_in_tracked_tree()
    assert len(failures) == 1 and "results/new.json" in failures[0]


def test_the_allowlist_cannot_rot(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An allowance with no decision, for a file that is gone, or for a file that no longer
    trips the gate is a failure: each is a line that would silently cover a future leak."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    (tmp_path / "results" / "cleaned.json").write_text('{"gain": 0.99}')
    old_bytes = b'{"clips_probed": 97}'
    (tmp_path / "results" / "old.json").write_bytes(old_bytes)
    old_sha = hashlib.sha256(old_bytes).hexdigest()
    (tmp_path / validate.PILOT_ALLOWLIST).write_text(
        f"results/old.json      D999  {old_sha}  no such decision\n"
        f"results/gone.json     D084  {old_sha}  file was deleted\n"
        f"results/cleaned.json  D084  {old_sha}  value was removed\n"
        "a line with no decision id\n")
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(
        validate, "_tracked_files",
        lambda: (["docs/DECISIONS.md", validate.PILOT_ALLOWLIST, "results/old.json", "results/cleaned.json"], []))
    failures = "\n".join(validate.gate_no_pilot_value_in_tracked_tree())
    assert "D999, which is not an entry" in failures
    assert "results/gone.json, which is not tracked" in failures
    assert "results/cleaned.json is on the allowlist and no longer trips" in failures
    assert "is not `path  Dnnn  sha256  reason`" in failures


def test_the_gate_names_the_fields_and_figures_the_release_gate_names() -> None:
    """Two lists of the same thing drift. The tracked-tree figure for 676 is anchored to its
    unit because the bare number matches unrelated values across a whole repository."""
    assert validate.PILOT_FIELDS == release.PILOT_FIELDS
    assert len(validate.PILOT_FIGURES) == len(release.PILOT_FIGURES)
    for ours, theirs in zip(validate.PILOT_FIGURES, release.PILOT_FIGURES, strict=True):
        assert theirs in ours


def test_the_readme_and_model_card_no_longer_deny_what_is_tracked() -> None:
    """The two sentences the gate's scan contradicted. They were false about the tree."""
    readme = " ".join((ROOT / "README.md").read_text().split())
    assert "No corpus frame, worker, factory or pilot value is in this repository" not in readme
    assert "PILOT-VALUE-ALLOWLIST.txt" in readme
    model_card = (ROOT / "docs" / "MODEL_CARD.md").read_text()
    assert "results/probe_manipulation.joblib" in model_card


# --- D087: every suffix the gate lists has a reader, and the verifier's evasions are cases ----

# One leak per data suffix. `test_every_data_suffix_the_gate_lists_is_actually_read` fails if
# a suffix is added to the gate without a case here, and if a case here stops tripping.
LEAK_BY_SUFFIX: dict[str, bytes] = {
    ".json": b'{"clips_probed": 12}',
    ".jsonl": b'{"arm": "a", "pairs_per_s": 3.1}\n{"arm": "b", "pairs_per_s": 4.0}\n',
    ".csv": b"arm,clips_probed\nfarneback,12\n",
    ".tsv": b"arm\tclips_probed\nfarneback\t12\n",
    ".yaml": b"arm: farneback\nclips_probed: 12\n",
    ".yml": b"arm: farneback\nclips_probed: 12\n",
}


def test_every_data_suffix_the_gate_lists_is_actually_read() -> None:
    """`.csv`, `.yaml` and `.yml` were on the list and matched by a JSON pattern, so a leak in
    any of them passed (the verification pass staged all three). A suffix nobody reads is a
    claim nobody keeps."""
    assert set(LEAK_BY_SUFFIX) == set(validate._DATA_SUFFIXES)
    for suffix, leak in LEAK_BY_SUFFIX.items():
        hits = validate.pilot_hits(f"results/leak{suffix}", leak)
        assert any("with a value" in h for h in hits), suffix


@pytest.mark.parametrize("rel, leak", [
    # The four JSON evasions the verification pass staged, each of which passed the old gate.
    ("results/leak.json", b'{"clips_probed": "12"}'),
    ("results/leak.json", b'{"flow_null_rate": null}'),
    ("results/leak.json", b'{"n_clips_probed": 12}'),
    ("results/leak.json", b'{"flow_null_rate" : 0.0}'),
    ("results/leak.json", b'{"open_failure_rate": false}'),
    # CSV: wide with a quoted header, wide with the column last, long.
    ("results/leak.csv", b'"arm","pairs_per_s"\n"farneback","3.1"\n'),
    ("results/leak.csv", b"arm,width,n_clips_probed\nfarneback,960,12\n"),
    ("results/leak.csv", b"field,value\nflow_null_rate,0.0\n"),
    ("results/LEAK.CSV", b"arm,clips_probed\nfarneback,12\n"),
    # YAML: nested, quoted key, list item, flow mapping, block value, quoted value.
    ("results/leak.yaml", b"farneback:\n  pairs_per_s: 3.1\n"),
    ("results/leak.yaml", b'"clips_probed": 12\n'),
    ("results/leak.yaml", b"arms:\n  - pairs_per_s: 3.1\n    name: farneback\n"),
    ("results/leak.yaml", b"arm: {name: farneback, pairs_per_s: 3.1}\n"),
    ("results/leak.yml", b"truncation:\n  missing: 0\n"),
    ("results/leak.yml", b"clips_probed: '12'\n"),
    # Prose: the unit closed up, and the two throughputs as rounded for prose.
    ("docs/NEW.md", b"a box 676px wide"),
    ("docs/NEW.md", b"Farneback 7.57 pairs/s on CPU"),
    ("docs/NEW.md", b"RAFT-small **21.5 pairs/s** on an A10G"),
])
def test_the_evasions_the_verification_pass_found_now_trip_the_gate(rel: str, leak: bytes) -> None:
    assert validate.pilot_hits(rel, leak), (rel, leak)


@pytest.mark.parametrize("rel, clean", [
    # A header with no row under it is a schema.
    ("results/x.csv", b"arm,clips_probed\n"),
    ("results/x.csv", b"arm,clips_probed\nfarneback,\n"),
    # The name in a cell, a comment or a string is not a key.
    ("results/x.csv", b"arm,note\nfarneback,clips_probed is withheld\n"),
    ("results/x.yaml", b"# clips_probed: 12 is withheld\nnote: clips_probed is withheld\n"),
    ("results/x.yaml", b"note: 'pairs_per_s: withheld'\n"),
    ("results/x.yaml", b"clears_null_ceiling: true\ngain: 0.99\n"),
    ("results/x.json", b'{"fields": ["clips_probed", "pairs_per_s"]}'),
    # Not data suffixes: the schema and the docs name these fields with example values.
    ("CONTRACTS.md", b"clips_probed: 12\n"),
    ("scripts/x.py", b'row = {"pairs_per_s": rate}\n'),
    # Numbers that only resemble the figures.
    ("docs/X.md", b"27.57 pairs/s and 121.5 pairs/s and 1676px"),
])
def test_what_the_wider_gate_still_does_not_fire_on(rel: str, clean: bytes) -> None:
    assert not validate.pilot_hits(rel, clean), (rel, clean)


def test_what_the_gate_is_known_to_miss() -> None:
    """Written down as a test so the limit in D087 is a measured one and not a hope: a pilot
    value under a name the gate was not given, or rounded in a way nobody listed, passes. If
    one of these starts tripping, the gate got wider and D087's limits paragraph is stale."""
    assert not validate.pilot_hits("results/x.json", b'{"probed_clips": 12}')
    assert not validate.pilot_hits("results/x.json", b'{"throughput": 7.6}')
    assert not validate.pilot_hits("docs/X.md", b"about 7.6 pairs/s on one worker")
    assert not validate.pilot_hits("docs/X.md", b"| farneback-cv2 (CPU) | 7.57 | 0.000 |")
    assert not validate.pilot_hits("results/x.toml", b"clips_probed = 12\n")
    assert not validate.pilot_hits("results/x.txt", b"clips_probed: 12\n")


def test_a_new_tracked_csv_or_yaml_with_a_pilot_value_fails_the_gate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """End to end, for the two formats that used to pass."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    (tmp_path / validate.PILOT_ALLOWLIST).write_text("")
    (tmp_path / "results" / "leak.csv").write_text("arm,clips_probed\nfarneback,12\n")
    (tmp_path / "results" / "leak.yaml").write_text("clips_probed: 12\n")
    (tmp_path / "results" / "schema.csv").write_text("arm,clips_probed\n")
    tracked = ["docs/DECISIONS.md", validate.PILOT_ALLOWLIST, "results/leak.csv",
               "results/leak.yaml", "results/schema.csv"]
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(validate, "_tracked_files", lambda: (list(tracked), []))
    failures = validate.gate_no_pilot_value_in_tracked_tree()
    assert len(failures) == 2
    assert any("results/leak.csv" in f for f in failures)
    assert any("results/leak.yaml" in f for f in failures)


def test_the_decision_states_the_formats_the_gate_reads() -> None:
    """D087 is where the narrower truth is written; it must name every suffix and no other."""
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text()
    entry = decisions[decisions.index("## D087"):]
    for suffix in validate._DATA_SUFFIXES:
        assert f"`{suffix}`" in entry, suffix


@pytest.mark.parametrize("rel, leak", [
    ("results/leak.json", b'{"\\u0070airs_per_s": 1.0}'),
    ("results/leak.jsonl", b'{"\\u0063lips_probed": 12}\n'),
    ("results/leak.yaml", b'{"pairs_per_s":1.0}'),
    ("results/leak.yaml", b'\xef\xbb\xbfpairs_per_s: 1.0\n'),
    ("results/leak.csv", b'\xef\xbb\xbfpairs_per_s,value\n1,2\n'),
    ("results/leak.tsv", b'\xef\xbb\xbfpairs_per_s\tvalue\n1\t2\n'),
])
def test_semantically_equivalent_key_encodings_trip_the_gate(rel: str, leak: bytes) -> None:
    assert validate.pilot_hits(rel, leak)


def test_semantically_valid_but_uninspectable_json_fails_closed() -> None:
    huge_integer = b'{"safe": ' + b"1" * 5000 + b'}'
    assert any("parser boundary" in hit for hit in validate.pilot_hits("results/x.json", huge_integer))
    deep = b"[" * 2000 + b"0" + b"]" * 2000
    assert any("parser boundary" in hit for hit in validate.pilot_hits("results/x.json", deep))


def test_yaml_double_quoted_unicode_key_spelling_trips_the_gate() -> None:
    assert validate.pilot_hits("results/leak.yaml", b'"\\x70airs_per_s": 1.0\n')
    assert validate.pilot_hits("results/leak.yaml", b'"\\u0070airs_per_s": 1.0\n')
    assert validate.pilot_hits("results/leak.yaml", b'"\\U00000070airs_per_s": 1.0\n')


def test_out_of_range_yaml_unicode_escape_spelling_does_not_crash_the_gate() -> None:
    assert validate.pilot_hits("results/note.yaml", b'"\\UFFFFFFFF": 1.0\n') == []


def test_yaml_explicit_anchored_and_unicode_keys_trip_the_gate() -> None:
    for leak in (
        b"? pairs_per_s\n: 999.0\n",
        b'? "pairs_per_s"\n: 999.0\n',
        b'? "\\u0070airs_per_s"\n: 999.0\n',
        b"? pairs_per_s # comment\n: 999.0\n",
        b"?\n  pairs_per_s\n: 999.0\n",
        b"?\n  pairs_per_s # comment\n: 999.0\n",
        b"&anchor pairs_per_s: 999.0\n",
        b"!tag pairs_per_s: 999.0\n",
        b"{ ? pairs_per_s : 999 }\n",
        b"{? pairs_per_s: 999}\n",
        b'{ ? "pairs_per_s" : 999 }\n',
        b'{\n  ? pairs_per_s\n  : 999\n}\n',
        b"? pairs_per_s\n",
        b"{? pairs_per_s}\n",
    b"?\n  pairs_per_s\n",
    b"- ?\n  pairs_per_s\n",
        b'? "pairs_\\\n per_s"\n: 999.0\n',
        b'{? "pairs_\\\n per_s": 999.0}\n',
    ):
        assert validate.pilot_hits("results/leak.yaml", leak), leak


def test_csv_parser_boundary_failures_fail_closed_instead_of_crashing() -> None:
    for leak in (
        b"a,b\nclips_probed,\x001\n",
        b"a\n" + b"1" * 200000 + b"\n",
    ):
        assert any("parser boundary" in hit for hit in validate.pilot_hits("results/x.csv", leak))


def test_allowlisted_file_digest_binding_rejects_accretion(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    original = b'{"clips_probed": 97}'
    target = tmp_path / "results" / "old.json"
    target.write_bytes(original)
    sha = hashlib.sha256(original).hexdigest()
    (tmp_path / validate.PILOT_ALLOWLIST).write_text(
        f"results/old.json  D084  {sha}  already public\n")
    tracked = ["docs/DECISIONS.md", validate.PILOT_ALLOWLIST, "results/old.json"]
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(validate, "_tracked_files", lambda: (list(tracked), []))
    assert validate.gate_no_pilot_value_in_tracked_tree() == []

    target.write_text('{"clips_probed": 97, "pairs_per_s": 999.0}')
    failures = validate.gate_no_pilot_value_in_tracked_tree()
    assert any("differs from its allowlisted sha256" in failure for failure in failures)


def test_pilot_allowlist_control_input_must_be_tracked_regular_and_utf8(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    original = b'{"clips_probed": 97}'
    (tmp_path / "results" / "old.json").write_bytes(original)
    sha = hashlib.sha256(original).hexdigest()
    (tmp_path / validate.PILOT_ALLOWLIST).write_text(
        f"results/old.json  D084  {sha}  already public\n")
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(
        validate, "_tracked_files",
        lambda: (["docs/DECISIONS.md", "results/old.json"], []))
    failures = validate.gate_no_pilot_value_in_tracked_tree()
    assert any("control input is not tracked" in failure for failure in failures)

    (tmp_path / validate.PILOT_ALLOWLIST).write_bytes(b"\xff\xfe")
    monkeypatch.setattr(
        validate, "_tracked_files",
        lambda: (["docs/DECISIONS.md", validate.PILOT_ALLOWLIST, "results/old.json"], []))
    failures = validate.gate_no_pilot_value_in_tracked_tree()
    assert any("control input is not UTF-8" in failure for failure in failures)


def test_pilot_scan_normalizes_invisible_format_and_unicode_whitespace() -> None:
    assert validate.pilot_hits("docs/leak.md", "676\u200bpx".encode())
    assert validate.pilot_hits("docs/leak.md", "676\u00a0px".encode())
    assert validate.pilot_hits("docs/leak.md", "120\u00a0pilot".encode())
    assert validate.pilot_hits("docs/leak.md", "676\ufe00px".encode())
    assert validate.pilot_hits("docs/leak.md", "676\u034fpx".encode())
    assert validate.pilot_hits("docs/leak.md", b"676\x00px")
    assert validate.pilot_hits("docs/leak.md", b"676&#xfe00;px")
    assert validate.pilot_hits("docs/leak.md", b"676\r\npx")
    assert validate.pilot_hits("docs/leak.md", b"676  px")
    assert validate.pilot_hits("docs/leak.md", b"120  pilot")
    assert validate.pilot_hits(
        "results/leak.json", '{"\\u0070airs_per_s": 1,'.encode())
    assert validate.pilot_hits(
        "results/leak.yaml", "pairs_per\u200b_s: 1\n".encode())


def test_fullwidth_hyphen_pdf_line_split_is_joined() -> None:
    text = validate._dehyphenated_pdf_text(
        "the knee is governed by the velocity discontinu\uff0d\n  ity")
    assert "discontinuity" in text


def test_html_numeric_character_references_do_not_hide_exact_pilot_figures() -> None:
    encoded = "".join(f"&#{ord(character)};" for character in "676 px")
    hits = validate.pilot_hits("docs/example.md", f"upper band {encoded}".encode())
    assert any("676 px" in hit for hit in hits)


def test_utf8_structured_keys_are_not_cleared_by_a_binary_looking_suffix() -> None:
    hits = validate.pilot_hits("docs/example.png", b'{"clips_probed": 12}')
    assert any("clips_probed" in hit for hit in hits)
    yaml_hits = validate.pilot_hits("docs/example.pdf", b'pairs_per_s: 99\n')
    assert any("pairs_per_s" in hit for hit in yaml_hits)


def test_ambient_git_index_cannot_hide_a_tracked_pilot_leak(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    (tmp_path / validate.PILOT_ALLOWLIST).write_text("")
    (tmp_path / "results" / "leak.json").write_text('{"clips_probed": 12}')
    subprocess.run([
        "git", "add", "docs/DECISIONS.md", validate.PILOT_ALLOWLIST, "results/leak.json"],
        cwd=tmp_path, check=True)
    fake_index = tmp_path / "fake-index"
    fake_index.write_bytes((tmp_path / ".git" / "index").read_bytes())
    env = os.environ.copy()
    env["GIT_INDEX_FILE"] = str(fake_index)
    subprocess.run(["git", "update-index", "--force-remove", "results/leak.json"],
                   cwd=tmp_path, env=env, check=True)
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setenv("GIT_INDEX_FILE", str(fake_index))
    tracked, enumeration_failures = validate._tracked_files()
    assert enumeration_failures == []
    assert "results/leak.json" in tracked
    assert any("results/leak.json" in failure
               for failure in validate.gate_no_pilot_value_in_tracked_tree())


def test_duplicate_allowlist_paths_are_malformed_control_input(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    original = b'{"clips_probed": 97}'
    (tmp_path / "results" / "old.json").write_bytes(original)
    sha = hashlib.sha256(original).hexdigest()
    (tmp_path / validate.PILOT_ALLOWLIST).write_text(
        f"results/old.json  D084  {'0' * 64}  stale duplicate\n"
        f"results/old.json  D084  {sha}  exact bytes\n")
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(
        validate, "_tracked_files",
        lambda: (["docs/DECISIONS.md", validate.PILOT_ALLOWLIST, "results/old.json"], []))
    failures = validate.gate_no_pilot_value_in_tracked_tree()
    assert any("duplicates results/old.json" in failure for failure in failures)


def test_yaml_explicit_keys_with_intervening_comment_lines_are_scanned() -> None:
    assert validate.pilot_hits("docs/leak.yaml", b"?\n # comment\n pairs_per_s\n")
    assert validate.pilot_hits("docs/leak.yaml", b"{?\n # comment\n pairs_per_s}")


def test_yaml_explicit_null_keys_with_crlf_are_scanned() -> None:
    assert validate.pilot_hits("docs/leak.yaml", b"? pairs_per_s\r\n")
    assert validate.pilot_hits("docs/leak.yaml", b'? "pairs_\\\r\n per_s"\r\n')


def test_sequence_nested_yaml_explicit_keys_are_scanned() -> None:
    assert validate.pilot_hits("docs/leak.yaml", b"?\n  - pairs_per_s\n: 999.0\n")
    assert validate.pilot_hits("docs/leak.yaml", b"?\n  - pairs_per_s\n")


def test_flow_sequence_explicit_yaml_keys_are_scanned() -> None:
    for payload in (
            b"? [pairs_per_s]\n: 999.0\n",
            b"?\n  - [pairs_per_s]\n: 999.0\n",
            b"{? [pairs_per_s]: 999.0}\n",
            b"?\n  - [x, pairs_per_s]\n: 999.0\n",
            b"{? [x, pairs_per_s]: 999.0}\n",
    ):
        assert validate.pilot_hits("docs/leak.yaml", payload) == ["field 'pairs_per_s' with a value"]
    assert validate.pilot_hits("docs/leak.yaml", b"{? [x]: 999.0}\n") == []


def test_block_scalar_explicit_yaml_keys_are_scanned() -> None:
    payload = b"? |-\n  pairs_per_s\n: 999.0\n"
    assert validate.pilot_hits("docs/leak.yaml", payload) == ["field 'pairs_per_s' with a value"]


def test_explicit_key_anchor_tag_and_sequence_spellings_are_scanned() -> None:
    payloads = (
        b"? &a\n  pairs_per_s\n: 999.0\n",
        b"? !!str\n  pairs_per_s\n: 999.0\n",
        b"? - pairs_per_s\n: 999.0\n",
        b"?\n- pairs_per_s\n: 999.0\n",
        b"?\n  -\n    pairs_per_s\n  : 999.0\n",
        b"?\n  - # comment\n    pairs_per_s\n  : 999.0\n",
    )
    for payload in payloads:
        assert validate.pilot_hits("docs/leak.yaml", payload) == ["field 'pairs_per_s' with a value"], payload


def test_explicit_key_same_indent_comment_does_not_end_key_scan() -> None:
    payload = b"?\n# comment\n  pairs_per_s\n: 999.0\n"
    assert validate.pilot_hits("docs/leak.yaml", payload) == ["field 'pairs_per_s' with a value"]


def test_compatibility_equivalent_fullwidth_pilot_figures_are_scanned() -> None:
    assert validate.pilot_hits("docs/leak.txt", "６７６ px".encode()) == ["figure '676 px'"]


def test_flow_sequence_explicit_key_comment_bracket_does_not_end_scan() -> None:
    payload = b"{? [x, # comment with ]\n  pairs_per_s]: 999.0}\n"
    assert validate.pilot_hits("docs/leak.yaml", payload) == ["field 'pairs_per_s' with a value"]
    for payload in (
            b"{? &a [x, pairs_per_s]: 999.0}\n",
            b"{? !!seq [x, pairs_per_s]: 999.0}\n",
            b"{? [']', pairs_per_s]: 999.0}\n",
            b"{? [[x], pairs_per_s]: 999.0}\n",
    ):
        assert validate.pilot_hits("docs/leak.yaml", payload) == ["field 'pairs_per_s' with a value"], payload


def test_unicode_escape_compatibility_spellings_do_not_hide_pilot_keys_or_figures() -> None:
    fullwidth_field = "ｐａｉｒｓ＿ｐｅｒ＿ｓ"
    field_escape = "".join(f"\\u{ord(c):04x}" for c in fullwidth_field)
    fullwidth_figure = "７．５６８"
    figure_escape = "".join(f"\\u{ord(c):04x}" for c in fullwidth_figure)
    ascii_figure_escape = "".join(f"\\u{ord(c):04x}" for c in "7.568")
    cases = [
        ("x.yaml", f'"{field_escape}": 1', "field 'pairs_per_s'"),
        ("x.json", '{"' + field_escape + '": 1}', "field 'pairs_per_s'"),
        ("x.json", '{"note":"' + ascii_figure_escape + '"}', "figure '7.568'"),
        ("x.json", '{"note":"' + figure_escape + '"}', "figure '7.568'"),
        ("x.yaml", 'note: "' + figure_escape + '"', "figure '7.568'"),
    ]
    for suffix, text, expected in cases:
        assert any(expected in hit for hit in validate.pilot_hits(suffix, text.encode())), (suffix, text)


def test_json_surrogate_pair_compatibility_spellings_do_not_hide_pilot_keys() -> None:
    mathematical = "𝐩𝐚𝐢𝐫𝐬_𝐩𝐞𝐫_𝐬"
    assert all(ord(character) > 0xFFFF for character in mathematical[:1])
    def escape_json_character(character: str) -> str:
        codepoint = ord(character)
        if codepoint < 0x10000:
            return f"\\u{codepoint:04x}"
        return (f"\\u{0xD800 + ((codepoint - 0x10000) >> 10):04x}"
                f"\\u{0xDC00 + ((codepoint - 0x10000) & 0x3FF):04x}")

    escaped = "".join(escape_json_character(character) for character in mathematical)
    hits = validate.pilot_hits("x.json", ('{"' + escaped + '": 1}').encode())
    assert hits == ["field 'pairs_per_s' with a value"]
    mathematical_figure = "𝟕.𝟓𝟔𝟖"
    escaped_figure = "".join(escape_json_character(character) for character in mathematical_figure)
    assert validate.pilot_hits(
        "x.json", ('{"note":"' + escaped_figure + '"}').encode()) == ["figure '7.568'"]
    long_yaml = "".join(f"\\U{ord(character):08x}" for character in mathematical_figure)
    assert validate.pilot_hits(
        "x.yaml", ('note: "' + long_yaml + '"').encode()) == ["figure '7.568'"]
    malformed = '{"' + escaped + '": 1,'
    assert validate.pilot_hits("x.json", malformed.encode()) == ["field 'pairs_per_s' with a value"]


def test_flow_explicit_key_non_delimiting_colon_does_not_truncate_scan() -> None:
    payload = b'{? a:b pairs_per_s: 1}\n'
    assert validate.pilot_hits("x.yaml", payload) == ["field 'pairs_per_s' with a value"]


def test_repeated_literal_question_marks_scan_linearly_without_false_clear() -> None:
    """Repeated `?` openers cost linear scanning work and never silently clear."""
    payload = ("key: |\n" + "  ? x\n" * 2000).encode()
    started = time.monotonic()
    hits = validate.pilot_hits("x.yaml", payload)
    assert time.monotonic() - started < 10
    assert hits == []
    hostile = ("key: |\n" + "  ? x\n" * 2000 + "? pairs_per_s\n").encode()
    assert validate.pilot_hits("x.yaml", hostile)


def test_hash_inside_plain_explicit_key_is_not_a_yaml_comment() -> None:
    payload = b'{? x#y pairs_per_s: 1}\n'
    assert validate.pilot_hits("x.yaml", payload) == ["field 'pairs_per_s' with a value"]


def test_render_invisible_markup_and_decoded_control_splits_do_not_hide_pilot_values() -> None:
    for text in (
            "67**6**px", "676<span></span>px", "676<!--x-->px",
            "67[]()6px", "67![]()6px", "67<script>x</script>6px",
            "67<div hidden>x</div>6px", "67<span style=\"display:none\">x</span>6px",
            "67![x](image.png)6px",
    ):
        assert any("676px" in hit for hit in validate.pilot_hits("x.md", text.encode()))
    assert any("clips_probed" in hit for hit in
               validate.pilot_hits("x.json", b'{"cl\\u0002ips_probed":12}'))


def test_d191_rendered_link_html_and_malformed_image_boundaries_do_not_hide_figures() -> None:
    assert validate.pilot_hits(
        "x.md", b'7.<span data-x="a>b"></span>568') == ["figure '7.568'"]
    for text in (
            "7.5[6](https://example.invalid)8",
            "7.5[6](https://example.invalid \"title\")8",
            "7.5[6](<https://example.invalid/a b> \"title\")8",
            "7.5[6](https://example.invalid/a_(b))8",
            "7.5[6][reference]8\n\n[reference]: https://example.invalid\n",
            "7.5`6`8", "7.5~~6~~8",
    ):
        assert validate.pilot_hits("x.md", text.encode()) == ["figure '7.568'"], text
    malformed = "prefix ![ broken-opener 7.568 visible suffix ![x](image.png) tail"
    assert validate.pilot_hits("x.md", malformed.encode()) == ["figure '7.568'"]


def test_d191_json_yaml_control_escapes_and_raw_nul_do_not_hide_fields_or_figures() -> None:
    field_cases = [
        ("x.json", b'{"pair\\u0000s_per_s": 1}'),
        ("x.json", b'{"pairs_\\u000bper_s":1}'),
        ("x.json", b'{"pairs_\\u001fper_s":1}'),
        ("x.json", b'{"pai\\brs_per_s": 1}'),
        ("x.json", b'{"pai\\frs_per_s": 1}'),
        ("x.yaml", b'"pai\\ars_per_s": 1'),
        ("x.yaml", b'"pai\\brs_per_s": 1'),
        ("x.yaml", b'"pai\\0rs_per_s": 1'),
        ("x.yaml", b'"pairs_\\x0Bper_s": 1'),
    ]
    for suffix, payload in field_cases:
        assert any("pairs_per_s" in hit for hit in validate.pilot_hits(suffix, payload)), payload
    assert validate.pilot_hits("x.json", b'{"x":"7.5\\b68"}') == ["figure '7.568'"]
    assert validate.pilot_hits("x.yaml", b'x: "7.5\\a68"') == ["figure '7.568'"]
    for suffix, payload in (
            ("x.json", b'{"pairs_per\x00s": 1}'),
            ("x.yaml", b'pairs_per\x00s: 1'),
    ):
        hits = validate.pilot_hits(suffix, payload)
        assert hits, payload
        assert not any(hit == "field 'pairs_per_s' with a value" for hit in hits), hits
        assert any("parser boundary" in hit for hit in hits), hits


def test_d191_yaml_flow_sequence_explicit_keys_are_scanned() -> None:
    for payload in (b"[? pairs_per_s: 1]", b"[? [x, pairs_per_s]: 1]"):
        assert validate.pilot_hits("x.yaml", payload) == ["field 'pairs_per_s' with a value"]



def test_d191_unclosed_markdown_comment_does_not_erase_visible_figure() -> None:
    assert validate.pilot_hits("x.md", b"prefix <!-- broken 7.568 visible tail") == ["figure '7.568'"]


def test_d192_bogus_comment_and_cdata_spellings_do_not_hide_figures() -> None:
    """HTML processing-instruction/declaration/CDATA-like forms contribute no visible prose."""
    for spelling in (
            b"7.5<?x?>68",
            b"7.5<!A>68",
            b"7.5<![CDATA[x]]>68",
            b"7.5<?xml version='1.0'?>68",
    ):
        hits = validate.pilot_hits("docs/leak.md", spelling)
        assert any("7.568" in hit for hit in hits), (spelling, hits)


def test_d192_underscore_emphasis_does_not_split_figures_but_snake_case_survives() -> None:
    hits = validate.pilot_hits("docs/leak.md", b"7._568_")
    assert any("7.568" in hit for hit in hits), hits
    # Intra-word underscores are literal prose characters, not emphasis: no joining occurs.
    assert not validate.pilot_hits("docs/leak.md", b"the figure is 7._5_68.")
    assert not validate.pilot_hits("docs/leak.md", b"value_7.5 suffix_68")
    yaml_hits = validate.pilot_hits("results/leak.yaml", "pairs_per\u200b_s: 1\n".encode())
    assert any("pairs_per_s" in hit for hit in yaml_hits), yaml_hits


def test_d192_inline_css_comments_and_escapes_do_not_launder_hidden_content() -> None:
    for style in (
            "display:/**/none",
            "display /*x*/ : /*y*/ none",
            "display:\\00006eone",
            "display:none",
    ):
        leak = f'7.<span style="{style}">junk</span>568 pairs/s'.encode()
        hits = validate.pilot_hits("docs/leak.md", leak)
        assert any("7.568" in hit for hit in hits), (style, hits)


def test_d192_yaml_alias_keys_are_scanned() -> None:
    hits = validate.pilot_hits("results/leak.yaml", b"a: &p pairs_per_s\n*p: 1\n")
    assert any("pairs_per_s" in hit for hit in hits), hits
    plain = validate.pilot_hits("results/leak.yaml", b"farneback:\n  pairs_per_s: 3.1\n")
    assert any("pairs_per_s" in hit for hit in plain), plain

def test_d193_visible_attribute_and_css_confusion_forms_stay_scanned() -> None:
    """Attribute/CSS lookalikes that browsers render visible may not erase pilot figures."""
    for markup in (
            '<span data-hidden>7.568</span>',
            '<span aria-hidden="true">7.568</span>',
            '<span class="hidden">7.568</span>',
            '<span data-style="display:none">7.568</span>',
            '<span style="xdisplay:none">7.568</span>',
            '<span style="font-family:hidden">7.568</span>'):
        assert validate.pilot_hits("docs/X.md", markup.encode()), markup


def test_d193_nested_and_fake_close_hidden_markup_cannot_launder_split() -> None:
    """Nested hidden elements and quoted fake close tags may not expose hidden content."""
    for markup in (
            '7.<span style="display:none"><span style="display:none">x</span>junk</span>568',
            '7.<span style="display:none"><em title="</span>">x</em></span>568',
            '7.<span hidden>x</span>568',
            '7.<span style="display: none !important">x</span>568'):
        assert validate.pilot_hits("docs/X.md", markup.encode()), markup


def test_d193_foreign_content_cdata_is_visible_text() -> None:
    """CDATA inside SVG foreign content renders visibly and must be scanned."""
    assert validate.pilot_hits(
        "docs/X.md", '<svg><text><![CDATA[7.568]]></text></svg>'.encode())
    # Outside foreign content the same bytes are a bogus comment and still may not split.
    assert validate.pilot_hits("docs/X.md", '7.5<![CDATA[x]]>68'.encode())


def test_d193_tagged_yaml_anchor_alias_keys_are_scanned() -> None:
    """Valid tagged anchors such as `&p !!str pairs_per_s` decode to the exact key."""
    assert validate.pilot_hits(
        "results/x.yaml", b"a: &p !!str pairs_per_s\n*p: 1\n")
    assert validate.pilot_hits("results/x.yaml", b"a: &p pairs_per_s\n*p: 1\n")


def test_d193_tracked_regular_bytes_refuses_symlinked_parents(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A symlinked parent directory may not substitute mutable outside bytes."""
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "input.json"
    target.write_text('{"clips_probed": 12}')
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "results").symlink_to(outside)
    monkeypatch.setattr(validate, "ROOT", tree)
    data, error = validate._tracked_regular_bytes("results/input.json")
    assert data is None
    assert error is not None and "symlink" in error


def test_d193_pdf_text_layer_is_scanned_for_pilot_figures(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The pilot gate scans extracted PDF text rather than clearing container bytes."""

    def fake_run(argv: object, **kwargs: object) -> object:
        class Out:
            returncode = 0
            stdout = "visible 7.568 text layer\n"
            stderr = ""
        return Out()

    monkeypatch.setattr("validate.subprocess.run", fake_run)
    monkeypatch.setattr("validate.shutil.which", lambda name: "/usr/bin/pdftotext")
    failures = validate._pdf_pilot_failures("docs/x.pdf")
    assert any("7.568" in failure for failure in failures)

    monkeypatch.setattr("validate.shutil.which", lambda name: None)
    absent = validate._pdf_pilot_failures("docs/x.pdf")
    assert any("pdftotext is absent" in failure for failure in absent)

def test_d194_css_cascade_and_quoted_strings_follow_browser_semantics() -> None:
    """Last-declaration cascade, first-duplicate attributes and quoted CSS strings."""
    # Visible in a browser: later display:block wins; the visible figure is scanned.
    assert validate.pilot_hits(
        "docs/X.md", '7.<span style="display:none; display:block">5</span>68'.encode())
    assert validate.pilot_hits(
        "docs/X.md", '<span style="display:none; display:block">7.568</span>'.encode())
    # Actually hidden: later display:none wins; hidden junk may not split the figure.
    assert validate.pilot_hits(
        "docs/X.md", '7.<span style="display:block; display:none">x</span>568'.encode())
    # HTML keeps the first duplicate attribute only.
    assert validate.pilot_hits(
        "docs/X.md",
        '<span style="display:block" style="display:none">7.568</span>'.encode())
    # A semicolon inside a quoted CSS string is not a declaration separator.
    assert validate.pilot_hits(
        "docs/X.md", '<span style="content:\';display:none;\'">7.568</span>'.encode())


def test_d194_important_cascade_and_visibility_collapse_hide() -> None:
    """`!important` outranks later normal declarations; `collapse` hides content."""
    assert validate.pilot_hits(
        "docs/X.md",
        '7.<span style="display:none!important; display:block">x</span>568'.encode())
    assert validate.pilot_hits(
        "docs/X.md",
        '<span style="display:none; display:block!important">7.568</span>'.encode())
    assert validate.pilot_hits(
        "docs/X.md", '7.<span style="visibility:collapse">x</span>568'.encode())


def test_d194_visibility_override_and_p_autoclose_scan_visible_content() -> None:
    """Visibility-visible descendants and `<p>` auto-closing expose visible text."""
    assert validate.pilot_hits(
        "docs/X.md",
        '<span style="visibility:hidden"><span style="visibility:visible">7.568</span></span>'.encode())
    assert validate.pilot_hits("docs/X.md", '<p hidden><div>7.568</div></p>'.encode())
    assert validate.pilot_hits("docs/X.md", '<p hidden><p>7.568</p>'.encode())


def test_d194_overlong_close_tag_does_not_drop_visible_bytes() -> None:
    """A whitespace-padded end tag beyond the lexing lookahead ends hidden content."""
    markup = '<span hidden>secret</span' + ' ' * 1020 + '>7.568'
    assert validate.pilot_hits("docs/X.md", markup.encode())


def test_d194_oversized_yaml_anchor_is_typed_failure() -> None:
    """Anchor spellings beyond the scanner bound fail closed rather than clearing."""
    hits = validate.pilot_hits("results/x.yaml", ("a: &" + "p" * 130 + " pairs_per_s\n").encode())
    assert any("anchor" in hit for hit in hits)


def test_d194_pdf_empty_text_layer_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty pdftotext layer is unscanned evidence, never silently clear."""

    def empty_pdf_text(
            argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 0, stdout="\n\x0c", stderr="")

    monkeypatch.setattr("validate.shutil.which", lambda name: "/fake/pdftotext")
    monkeypatch.setattr("validate.subprocess.run", empty_pdf_text)
    failures = validate._pdf_pilot_failures("docs/x.pdf")
    assert any("empty text layer" in failure for failure in failures)


def test_d194_hyphen_joined_pdf_variant() -> None:
    """Line-break hyphens reconstruct the visible hyphenated wording."""
    assert validate._hyphen_joined_pdf_text("proving pixel-\n  level agreement") == \
        "proving pixel-level agreement"
    assert validate._dehyphenated_pdf_text("proving pixel-\n  level agreement") == \
        "proving pixellevel agreement"


def test_d194_unicode_hyphen_spellings_are_scanned() -> None:
    """Continuous U+2010-U+2015 hyphen spellings scan as ASCII hyphenated figures."""
    for hyphen in ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015"):
        text = f"676{hyphen}px" if hyphen else ""
        # The exact pilot figure uses an ASCII space; this probes hyphen unification in
        # scan variants without asserting a figure that is not configured.
        assert hyphen not in validate._unify_scan_hyphens(text)

def test_d195_css_escaped_quotes_do_not_end_strings() -> None:
    """A backslash-escaped quote is CSS string content, not a delimiter."""
    assert validate.pilot_hits(
        "docs/X.md",
        '<span style="content:\'\\\';display:none;\'; display:inline">7.568</span>'.encode())
    assert validate.pilot_hits(
        "docs/X.md",
        "<span style='content:\"\\\";display:none;b\"'>7.568</span>".encode())


def test_d195_unclosed_css_comment_hides_to_end_of_style() -> None:
    """An unclosed comment extends to end-of-input, so `display:none/*` hides."""
    assert validate.pilot_hits(
        "docs/X.md", '7.<span style="display:none/*">x</span>568'.encode())


def test_d195_invalid_later_declarations_drop_like_browser_parse_errors() -> None:
    """Invalid display/visibility values never override valid earlier declarations."""
    assert validate.pilot_hits(
        "docs/X.md", '7.<span style="display:none; display:block garbage">x</span>568'.encode())
    assert validate.pilot_hits(
        "docs/X.md",
        '7.<span style="visibility:hidden; visibility:visible garbage">x</span>568'.encode())
    # Valid multi-keyword display spellings still cascade.
    assert validate.pilot_hits(
        "docs/X.md", '<span style="display:none; display:inline flow">7.568</span>'.encode())


def test_d195_ancestor_end_tag_implies_inline_closure() -> None:
    """Browser tree construction pops open inline elements at ancestor end tags."""
    assert validate.pilot_hits(
        "docs/X.md", '<div><span hidden>hidden</div>visible 7.568'.encode())


def test_d195_long_flow_explicit_keys_are_scanned() -> None:
    """No valid explicit key, however long, places a pilot field beyond the scan."""
    payload = ("{? [" + "a" * 600 + ", pairs_per_s]: 1}\n").encode()
    assert validate.pilot_hits("results/x.yaml", payload)


def test_d195_minus_and_hyphen_bullet_pdf_line_breaks() -> None:
    """U+2212/U+2043 end-of-line hyphenation reconstructs in both PDF variants."""
    assert validate._hyphen_joined_pdf_text("proving pixel\u2212\n  level") == \
        "proving pixel\u2212level"
    assert validate._dehyphenated_pdf_text("proving pixel\u2043\n  level") == \
        "proving pixellevel"

def test_d196_comment_opener_inside_css_string_is_string_content() -> None:
    """`/*` inside a quoted string is not a comment opener; hiding still classifies."""
    assert validate.pilot_hits(
        "docs/X.md", '7.<span style="content:\'/*\';display:none">x</span>568'.encode())
    assert validate.pilot_hits(
        "docs/X.md", '7.<span style="display:/*x*/none">x</span>568'.encode())


def test_d196_unclosed_inline_descendant_does_not_extend_hiding() -> None:
    """An ancestor end tag pops unclosed inline descendants and the hidden element."""
    assert validate.pilot_hits(
        "docs/X.md", '<div><span hidden><b>x</div>visible 7.568'.encode())


def test_d196_multiline_anchor_scalar_expands() -> None:
    """A valid line-broken plain scalar after an anchor expands at alias spellings."""
    assert validate.pilot_hits("results/x.yaml", b"a: &p\n  pairs_per_s\n*p: 1\n")
    assert validate.pilot_hits("results/x.yaml", b"a: &p pairs_per_s\n*p: 1\n")
