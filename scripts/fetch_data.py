"""Restore SHA256-pinned release evidence or raw data into the repository.

Uses authenticated GitHub CLI for private releases; supports an offline asset
directory shared through OneDrive. Existing valid files are retained.
"""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def fetch(bundle, manifest, asset_dir=None, verify_only=False):
    members = bundle['files']
    missing = [item for item in members if not (ROOT/item['path']).is_file()
               or digest(ROOT/item['path']) != item['sha256']]
    if not missing:
        print(bundle['name']+': all '+str(len(members))+' files match their recorded hashes.')
        return
    if verify_only:
        raise RuntimeError(bundle['name']+': '+str(len(missing))+' missing or changed files.')
    cache=ROOT/'.cache/downloads'
    cache.mkdir(parents=True,exist_ok=True)
    asset=(asset_dir/bundle['asset']) if asset_dir else cache/bundle['asset']
    if not asset.exists():
        if asset_dir:
            raise FileNotFoundError(asset)
        if not shutil.which('gh'):
            raise RuntimeError('Install/authenticate GitHub CLI (gh auth login), or use --from-dir PATH.')
        subprocess.run(['gh','release','download',manifest['release_tag'],'--repo',manifest['repository'],
                        '--pattern',bundle['asset'],'--dir',str(cache)],check=True)
    if digest(asset) != bundle['sha256']:
        raise RuntimeError('Asset hash mismatch: '+str(asset)+'. Retain it for inspection; do not extract it.')
    with zipfile.ZipFile(asset) as archive:
        for item in missing:
            member=PurePosixPath(item['path'])
            if member.is_absolute() or '..' in member.parts or member.parts[0] not in {'data','outputs'}:
                raise ValueError('Unacceptable destination: '+item['path'])
            destination=(ROOT/item['path']).resolve()
            if not destination.is_relative_to(ROOT):
                raise ValueError('Destination is outside the repository')
            if destination.exists():
                raise FileExistsError('Existing changed file preserved: '+str(destination)+
                                      '. Move it aside explicitly before restoring this snapshot.')
            destination.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as stream:
                temporary=Path(stream.name)
                with archive.open(item['path']) as source:
                    shutil.copyfileobj(source,stream)
            if digest(temporary) != item['sha256']:
                temporary.unlink()
                raise RuntimeError('Member hash mismatch: '+item['path'])
            temporary.replace(destination)
    print(bundle['name']+': restored '+str(len(missing))+' files.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',choices=['evidence','raw','all'],default='evidence')
    parser.add_argument('--from-dir',type=Path)
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args()
    manifest=json.loads((ROOT/'data/manifest.json').read_text())
    for bundle in manifest['bundles']:
        if args.bundle=='all' or bundle['group']==args.bundle:
            fetch(bundle,manifest,args.from_dir,args.verify_only)


if __name__=='__main__':
    main()
