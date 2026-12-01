"""Pinned, offline PropBank frames. Inventory lookup, never a roleset predictor."""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha1, sha256
from pathlib import Path
from subprocess import check_output
from xml.etree import ElementTree as ET

REVISION = "ccafedadc65bbb73e8b0dfff47ade8bf4ae7db3e"
SOURCE = "https://github.com/propbank/propbank-frames"
LICENSE = "CC BY-SA 4.0"


def _git(directory, *args):
    return check_output(["git", "-C", str(directory), *args])


def _verified_files(directory):
    directory = Path(directory).resolve()
    if Path(_git(directory, "rev-parse", "--show-toplevel").decode().strip()).resolve() != directory:
        raise ValueError("Expected explicit PropBank checkout root")
    if _git(directory, "rev-parse", "HEAD").decode().strip() != REVISION:
        raise ValueError("PropBank revision mismatch")
    listing = _git(directory, "ls-tree", "-r", "-z", REVISION, "--", "frames", "LICENSE")
    for item in listing.split(b"\0"):
        if not item:
            continue
        meta, name = item.split(b"\t", 1)
        mode, kind, expected = meta.decode().split()
        name = name.decode()
        if name != "LICENSE" and not name.endswith(".xml"):
            continue
        if mode != "100644" or kind != "blob":
            raise ValueError("Unexpected PropBank tree entry: " + name)
        path = directory / name
        if not path.resolve().is_relative_to(directory) or path.is_symlink():
            raise ValueError("Unexpected frame path: " + name)
        raw = path.read_bytes()
        actual = sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if actual != expected:
            raise ValueError("PropBank file integrity mismatch: " + name)
        yield name, raw, actual


def _element(node):
    """Preserve publisher element tags, attributes, text, tails and child order."""
    return {"tag": node.tag, "attributes": dict(node.attrib), "text": node.text,
            "tail": node.tail, "children": [_element(c) for c in node]}


class PropBank:
    """Explicit verified local checkout, no network or model initialization."""
    def __init__(self, directory):
        self._index = defaultdict(list)
        digest = sha256()
        count = byte_count = 0
        license_hash = None
        for name, raw, blob in _verified_files(directory):
            digest.update((name + "\0" + blob + "\n").encode())
            if name == "LICENSE":
                license_hash = sha256(raw).hexdigest()
                continue
            count += 1
            byte_count += len(raw)
            root = ET.fromstring(raw)
            for predicate in root.iter("predicate"):
                for roleset in predicate.findall("roleset"):
                    self._index[roleset.attrib["id"]].append({
                        "file": name, "git_blob_sha1": blob,
                        "publisher_predicate": dict(predicate.attrib),
                        "roleset": _element(roleset),
                    })
        if count != 7311 or len(self._index) != 10687 or license_hash is None:
            raise ValueError("PropBank inventory cardinality drift")
        self.provenance = {"source": SOURCE, "revision": REVISION, "license": LICENSE,
                           "license_sha256": license_hash, "tree_manifest_sha256": digest.hexdigest(),
                           "xml_files": count, "xml_bytes": byte_count, "rolesets": len(self._index)}

    def lookup(self, roleset):
        """Exact publisher ID only; no inference, aliases or filtering."""
        entries = deepcopy(self._index.get(roleset, []))
        return {"roleset_id": roleset, "entries": entries,
                "status": "available" if entries else "unmapped",
                "provider": dict(self.provenance),
                "interpretation": "Publisher definitions and examples, not assigned sentence roles."}

    def aliases(self):
        """All publisher alias spellings and POS, with their original roleset IDs."""
        found=set()
        for roleset,entries in self._index.items():
            for entry in entries:
                for child in entry["roleset"]["children"]:
                    if child["tag"]!="aliases": continue
                    for alias in child["children"]:
                        if alias["tag"]=="alias" and alias["text"]:
                            found.add((alias["text"],alias["attributes"].get("pos",""),roleset))
        return sorted(found)
