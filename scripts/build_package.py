"""Build the WorkSwarm 0.2.9 directory package from explicitly listed source files."""
from hashlib import sha256
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'agione-workspace'
FILES = ('README.md', 'extension.yaml', 'extension.py', 'agione_api.py', 'agione_secrets.py',
         'agione_catalog_details.py', 'agione_sites.py',
         'frontend/dist/index.html', 'frontend/dist/style.css', 'frontend/dist/app.js')


def main():
    manifest = (SOURCE / 'extension.yaml').read_text(encoding='utf-8')
    versions = re.findall(r'^version: ([0-9]+\.[0-9]+\.[0-9]+)$', manifest, re.M)
    if len(versions) != 1 or 'id: agione-workspace\n' not in manifest or 'package_type: application\n' not in manifest:
        raise SystemExit('Unexpected plugin manifest')
    name = f'agione-workspace-workswarm-0.2.9-{versions[0]}.zip'
    output = ROOT / 'dist' / name
    if output.parent.is_symlink() or output.parent.is_junction() or output.exists() or output.is_symlink():
        raise SystemExit('Output already exists or is not a normal directory')
    data = {}
    for rel in FILES:
        path = SOURCE / rel
        if not path.is_file() or not path.resolve().is_relative_to(SOURCE.resolve()):
            raise SystemExit(f'Missing or outside the source directory: {rel}')
        lineage = (path, *(ROOT / parent for parent in path.relative_to(ROOT).parents if parent != Path('.')))
        if any(member.is_symlink() or member.is_junction() for member in lineage):
            raise SystemExit(f'Linked source path: {rel}')
        content = path.read_bytes()
        if b'synthetic-' in content or b'fixture-network' in content:
            raise SystemExit(f'Test material in package: {rel}')
        if path.suffix == '.py':
            compile(content, rel, 'exec')
        data[f'agione-workspace/{rel}'] = content
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, 'x') as archive:
        for rel, content in data.items():
            info = ZipInfo(rel, date_time=(2026, 12, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content, compresslevel=9)
    with ZipFile(output) as archive:
        if archive.testzip() is not None or archive.namelist() != list(data) or any(archive.read(f) != b for f, b in data.items()):
            raise SystemExit('Package read-back failed')
    payload = output.read_bytes()
    print(f'{name} | {len(data)} files | {len(payload)} bytes | {sha256(payload).hexdigest()}')


if __name__ == '__main__':
    main()
