import argparse
import json
import sys
from pathlib import Path

from . import Session, generate_key, require


def main():
    cli = argparse.ArgumentParser(prog="python -m pii_relay")
    commands = cli.add_subparsers(required=True, dest="command")
    commands.add_parser("keygen").add_argument("key")
    for name in ["prepare", "serve", "export"]:
        cmd = commands.add_parser(name)
        cmd.add_argument("key")
        cmd.add_argument("vault")
        if name == "prepare":
            cmd.add_argument("source")
            cmd.add_argument("--terms", type=Path, help="Local file of extra sensitive terms, one per line")
            cmd.add_argument("--aliases", action="store_true")
            cmd.add_argument("--ttl", type=int, default=3600)
            cmd.add_argument("--write", type=int, nargs="+", default=[])
        else:
            cmd.add_argument("proposal")
            if name == "export":
                cmd.add_argument("output")
    a = cli.parse_args()
    if a.command == "keygen":
        generate_key(a.key)
    elif a.command == "prepare":
        terms = a.terms.read_text().splitlines() if a.terms else []
        session = Session(a.source, realistic=a.aliases, terms=terms, ttl=a.ttl)
        print(json.dumps(session.preview(), indent=2, ensure_ascii=False))
        print("Writable indices", a.write)
        require(input("Check for missed personal data. Type APPROVE to release this view > ") == "APPROVE")
        session.approve(a.write)
        session.save(a.vault, a.key)
    elif a.command == "serve":
        from .server import serve
        serve(Session.load(a.vault, a.key), a.proposal, a.key)
    else:
        session = Session.load(a.vault, a.key)
        change = session.review(a.proposal, a.key)
        preview = session.preview()
        for edit in change["edits"]:
            print(json.dumps(dict(before=preview[edit["index"]], after=edit["text"]), indent=2, ensure_ascii=False))
        require(input("Type EXPORT to write the restored document > ") == "EXPORT")
        session.export(**change, output=a.output)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("Request failed. Check format, paths, permissions, edits and expiry.", file=sys.stderr)
        sys.exit(1)
