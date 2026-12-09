import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_status_table_is_current_and_covers_the_registered_twelve() -> None:
    subprocess.run([sys.executable, "scripts/readme_status.py", "--check"], cwd=ROOT, check=True)
    text = (ROOT / "README.md").read_text()
    table = text.split("<!-- status:start -->", 1)[1].split("<!-- status:end -->", 1)[0]
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    assert len(card["claims"]) == 12
    for row in card["claims"]:
        assert f"| `{row['id']}` | **{row['status']}** |" in table
    assert "not tested yet" in table
    assert "holds in the pilot" in table
    assert "fails in the pilot" in table
    assert re.search(r"\| Decision entries \|", table)
