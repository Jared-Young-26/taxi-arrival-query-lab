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
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
UNAVAILABLE_EXIT = 3


class AssetUnavailable(RuntimeError):
    """No download route reached the release asset; the message says what to do instead."""


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def _gh(*args, **kwargs):
    return subprocess.run(['gh',*args],check=True,**kwargs)


def download(name, manifest, cache):
    """Fetch one release asset into cache, trying each route in turn. The caller checks its hash."""
    repo, tag = manifest['repository'], manifest['release_tag']
    target = cache/name
    partial = cache/(name+'.part')
    tried = []
    if shutil.which('gh'):
        try:  # authenticated CLI; covers private releases
            _gh('release','download',tag,'--repo',repo,'--pattern',name,'--dir',str(cache),'--clobber')
            return
        except subprocess.CalledProcessError:
            tried.append('gh release download')
            print('  gh release download failed; trying the REST asset endpoint',file=sys.stderr)
        try:  # REST asset endpoint; works where the CLI's release command cannot
            ids = _gh('api','repos/'+repo+'/releases/tags/'+tag,'--jq','.assets[] | select(.name=="'+name+'") | .id',
                      capture_output=True,text=True).stdout.split()
            if ids:
                with partial.open('wb') as stream:
                    _gh('api','-H','Accept: application/octet-stream','repos/'+repo+'/releases/assets/'+ids[0],
                        stdout=stream)
                partial.replace(target)
                return
            tried.append('gh api (asset not listed)')
        except subprocess.CalledProcessError:
            tried.append('gh api')
            print('  gh api failed; trying an anonymous download',file=sys.stderr)
    else:
        tried.append('gh (not installed)')
    url = 'https://github.com/'+repo+'/releases/download/'+tag+'/'+name
    try:  # anonymous download; succeeds only when the release is public
        with urllib.request.urlopen(url,timeout=60) as response, partial.open('wb') as stream:
            shutil.copyfileobj(response,stream,1<<20)
        partial.replace(target)
        return
    except (urllib.error.URLError, OSError) as error:
        tried.append('anonymous HTTPS ('+str(getattr(error,'code',None) or error)+')')
    finally:
        partial.unlink(missing_ok=True)
    raise AssetUnavailable(
        'Could not download '+name+' (tried: '+', '.join(tried)+').\n'
        'This release may be private or need a sign-in. Do one of:\n'
        '  1. Install GitHub CLI, run `gh auth login` with an account that can read '+repo+', and rerun.\n'
        '  2. Ask the owner for the release ZIPs (for example a shared OneDrive folder) and rerun with\n'
        '     --from-dir PATH_TO_THAT_FOLDER.\n'
        '  3. Put '+name+' in .cache/downloads/ yourself and rerun.\n'
        'Every route checks the same SHA256 from data/manifest.json before extracting.')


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
            raise AssetUnavailable(bundle['asset']+' is not in '+str(asset_dir)+'.')
        download(bundle['asset'],manifest,cache)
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
    try:
        for bundle in manifest['bundles']:
            if args.bundle=='all' or bundle['group']==args.bundle:
                fetch(bundle,manifest,args.from_dir,args.verify_only)
    except AssetUnavailable as error:
        print(error,file=sys.stderr)
        sys.exit(UNAVAILABLE_EXIT)


if __name__=='__main__':
    main()
