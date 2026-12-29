"""Run from the repository root with python -m examples.demo."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from pii_relay import Session, generate_key


def simulated_agent(view):
    units = next(b for b in view["blocks"] if b["location"] == "R1:units")
    return [{"index": units["index"], "text": str(int(units["text"]) * 11 // 10)}]


with TemporaryDirectory() as temp:
    folder = Path(temp)
    key, vault, proposal, output = [folder / f for f in ("key", "session", "edits", "new.json")]
    generate_key(key)
    session = Session("examples/customers.json", realistic=True)
    # These assertions and automatic approval are ONLY for this synthetic fixture.
    assert session.preview()[3]["location"] == "R1:units"
    session.approve([3])
    session.save(vault, key)
    view = session.read()
    print("Protected blocks", json.dumps(view["blocks"][:5], ensure_ascii=False))
    session.propose(view["task"], simulated_agent(view), proposal, key)
    local = Session.load(vault, key)
    change = local.review(proposal, key)
    assert change["edits"] == [{"index": 3, "text": "5500"}]
    local.export(**change, output=output)
    expected = json.loads(Path("examples/customers.json").read_bytes())
    expected[0]["units"] = 5500
    assert json.loads(output.read_bytes()) == expected
    print("Verified 5000 → 5500. All other values preserved.")
