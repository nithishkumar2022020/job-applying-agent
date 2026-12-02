"""Reproducible unpacking of the licensed, pinned upstream dependency artifact."""
import hashlib
import json
import tarfile
from pathlib import Path, PurePosixPath

BASE=Path(__file__).resolve().parent.parent


def source_root(base=BASE):
    base=Path(base)
    vendor=base/'third_party/career_agent'
    manifest=json.loads((vendor/'PROVENANCE.json').read_text())
    archive=vendor/manifest['archive']
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=manifest['sha256']:
        raise ValueError('Pinned upstream source checksum differs; dependency was not executed')
    root=base/'data/upstream'/manifest['commit']
    if not (root/'.ready').exists():
        root.mkdir(parents=True,exist_ok=True,mode=0o700)
        with tarfile.open(archive,'r:gz') as source:
            members=source.getmembers()
            if len(members)>3000 or sum(member.size for member in members)>100_000_000:
                raise ValueError('Upstream archive exceeds bounds')
            for member in members:
                path=PurePosixPath(member.name)
                if path.is_absolute() or '..' in path.parts or not (member.isfile() or member.isdir()):
                    raise ValueError('Unsafe upstream archive entry')
            source.extractall(root,members=members,filter='data')
        (root/'.ready').write_text(manifest['sha256'])
    return root
