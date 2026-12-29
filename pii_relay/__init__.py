"""Trusted host SDK. Never expose Session objects or vault keys to a model."""
import base64
import json
from functools import wraps
import os
import secrets
import subprocess
import time
from pathlib import Path

from cryptography.fernet import Fernet

from .detect import aliases, split
from .formats import document, require

ENGINE = Path(__file__).resolve().parents[1] / "relay"


def store(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
        f.write(data)


def generate_key(path):
    store(path, Fernet.generate_key())


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def engine(blocks, names, edits):
    payload = encode(dict(blocks=blocks, aliases=names, edits=edits))
    require(len(payload) <= 32_000_000)
    result = subprocess.run([ENGINE, "document"], input=payload, capture_output=True, timeout=20)
    require(result.returncode == 0)
    return json.loads(result.stdout)


def sanitized(fn):
    """Keep parser diagnostics, input fragments and paths out of public errors."""
    @wraps(fn)
    def call(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception:
            pass
        raise ValueError("Document operation rejected")
    return call


class Session:
    @sanitized
    def __init__(self, source, *, realistic=False, terms=(), ttl=3600):
        path = Path(source)
        require(0 < ttl <= 86400 and path.stat().st_size <= 8_000_000)
        raw = path.read_bytes()
        fields, _ = document(path.suffix.lower(), raw)
        require(0 < len(fields) <= 50000)
        blocks = [([dict(kind="literal", value=text)] if path.suffix.lower() == ".json" and not kind
                   else split(text, kind, terms)) for _, text, kind in fields]
        locked = [i for i, (label, _, kind) in enumerate(fields)
                  if kind or (path.suffix.lower() == ".json" and not label.endswith(":units"))]
        names = aliases("\n".join(v for _, v, _ in fields)) if realistic else []
        result = engine(blocks, names, [])
        require(result["restored"] == [text for _, text, _ in fields])
        self._state = dict(task=secrets.token_hex(16), expires=time.time()+ttl,
                           raw=base64.b64encode(raw).decode(), ext=path.suffix.lower(),
                           blocks=blocks, names=names, labels=[x[0] for x in fields],
                           view=result["visible"], locked=locked, scope=None)

    def _live(self):
        require(time.time() < self._state["expires"])

    def preview(self):
        """Local only. All candidates, including ambiguous names, need review."""
        self._live()
        s = self._state
        locked = set(s["locked"])
        return [dict(index=i, location=s["labels"][i], text=text, locked=i in locked,
                     candidates=[p["kind"] for p in s["blocks"][i] if p["kind"] != "literal"])
                for i, text in enumerate(s["view"])]

    def approve(self, writable=()):
        self._live()
        s = self._state
        require(s["scope"] is None)
        indices = list(writable)
        require(all(type(i) is int and 0 <= i < len(s["view"]) for i in indices))
        require(not set(indices).intersection(s["locked"]))
        s["scope"] = sorted(set(indices))

    def read(self):
        self._live()
        s = self._state
        require(s["scope"] is not None)
        return dict(task=s["task"], writable=s["scope"].copy(), blocks=self.preview())

    def save(self, vault, key):
        self._live()
        require(self._state["scope"] is not None)
        store(vault, Fernet(Path(key).read_bytes()).encrypt(encode(self._state)))

    @classmethod
    def load(cls, vault, key):
        session = cls.__new__(cls)
        cipher = Fernet(Path(key).read_bytes())
        session._state = json.loads(cipher.decrypt(Path(vault).read_bytes(), ttl=86400))
        session._live()
        return session

    @sanitized
    def _validate(self, task, edits):
        self._live()
        s = self._state
        require(task == s["task"] and s["scope"] is not None)
        require(type(edits) is list and 0 < len(edits) <= 5000)
        changes = []
        allowed = set(s["scope"])
        for edit in edits:
            require(type(edit) is dict and set(edit) == {"index", "text"})
            i, text = edit["index"], edit["text"]
            require(type(i) is int and i in allowed and type(text) is str)
            require(all(c in "\t\r\n" or ord(c) >= 32 for c in text))
            changes.append(dict(index=i, text=text))
        require(len(encode(changes)) <= 1048576)
        result = engine(s["blocks"], s["names"], changes)
        require(result["visible"] == s["view"])
        fields, writer = document(s["ext"], base64.b64decode(s["raw"]))
        require([f[0] for f in fields] == s["labels"])
        require(["".join(p["value"] for p in b) for b in s["blocks"]] == [f[1] for f in fields])
        output = writer(result["restored"])
        self._live()
        return output

    def propose(self, task, edits, proposal, key):
        self._validate(task, edits)
        sealed = Fernet(Path(key).read_bytes()).encrypt(encode(dict(task=task, edits=edits)))
        store(proposal, sealed)

    def review(self, proposal, key):
        self._live()
        data = json.loads(Fernet(Path(key).read_bytes()).decrypt(Path(proposal).read_bytes(), ttl=86400))
        require(data["task"] == self._state["task"])
        return data

    def export(self, task, edits, output):
        require(Path(output).suffix.lower() == self._state["ext"])
        store(output, self._validate(task, edits))
