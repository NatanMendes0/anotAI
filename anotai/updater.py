"""Per-user Windows updates: verify, unpack side by side, then switch after UI startup."""
from dataclasses import dataclass
import hashlib
import logging
import platform
import plistlib
import posixpath
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
import uuid
import zipfile

import requests

from . import REPOSITORY as REPO
API_BASE = 'https://api.github.com/repos/NatanMendes0/anotAI'
ASSET_HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}
PREFIX = 'AnotAI-windows-x64-'
VERSION = r'v(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})'
MAX_ARCHIVE = 1024 ** 3
MAX_EXPANDED = 3 * 1024 ** 3
MAX_ENTRIES = 15_000
TRIAL_ARG = '--anotai-update-trial'
ROLLBACK_ARG = '--anotai-update-rollback'
WINDOWS_DEVICES = re.compile(r'(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$)', re.I)
LOG = logging.getLogger(__name__)


class UpdateError(RuntimeError):
    pass


def version(tag):
    match = re.fullmatch(VERSION, tag) if isinstance(tag, str) else None
    if not match:
        raise UpdateError('Versão de atualização inválida.')
    return tuple(int(part) for part in match.groups())


def install_root():
    if sys.platform == 'darwin' and getattr(sys, 'frozen', False):
        app = Path(sys.executable).resolve().parents[2]
        if app.suffix == '.app':
            return app.parent / '.anotai-updates'
    local = os.environ.get('LOCALAPPDATA', '')
    if sys.platform == 'win32' and getattr(sys, 'frozen', False) and local and Path(local).is_absolute():
        return Path(local).resolve() / 'Programs' / 'AnotAI'
    return None


@dataclass(frozen=True)
class Asset:
    tag: str
    url: str
    sha256: str
    size: int


def asset_prefix():
    if sys.platform == 'darwin':
        if platform.machine() != 'arm64':
            raise UpdateError('Esta release está disponível para Macs com Apple Silicon.')
        return 'AnotAI-macOS-arm64-'
    return PREFIX


def verified_asset(release, tag):
    version(tag)
    if release.get('tag_name') != tag or release.get('draft') is not False or release.get('prerelease') is not False:
        raise UpdateError('A release não é uma versão estável do AnotAI.')
    name = f'{asset_prefix()}{tag}.zip'
    url = f'{REPO}/releases/download/{tag}/{name}'
    for asset in release.get('assets', ()):
        if asset.get('name') != name or asset.get('browser_download_url') != url:
            continue
        digest, size = asset.get('digest'), asset.get('size')
        if (not isinstance(digest, str) or not re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest)
                or type(size) is not int or not 0 < size <= MAX_ARCHIVE):
            break
        return Asset(tag, url, digest[7:].lower(), size)
    raise UpdateError('O GitHub não forneceu tamanho e SHA-256 válidos para o pacote oficial.')


def _response(url, *, stream=False):
    return requests.get(url, timeout=(10, 45), stream=stream, allow_redirects=False,
                        headers={'User-Agent': 'AnotAI-Windows-Updater', 'Accept': 'application/vnd.github+json'})


def _approved_url(url):
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == 'https' and parsed.hostname in ASSET_HOSTS and parsed.port in (None, 443)
                and parsed.username is None and parsed.password is None and not parsed.fragment)
    except ValueError:
        return False


def _download(asset, path, progress):
    url = asset.url
    for _ in range(5):
        if not _approved_url(url):
            raise UpdateError('O download foi redirecionado para um endereço não autorizado.')
        with _response(url, stream=True) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                url = response.headers.get('Location', '')
                continue
            if response.status_code != 200:
                raise UpdateError(f'O GitHub não entregou o pacote (HTTP {response.status_code}).')
            digest, received = hashlib.sha256(), 0
            with path.open('xb') as file:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    received += len(chunk)
                    if received > asset.size:
                        raise UpdateError('O pacote excedeu o tamanho publicado pelo GitHub.')
                    file.write(chunk)
                    digest.update(chunk)
                    progress(min(95, received * 95 // asset.size))
            if received != asset.size or digest.hexdigest() != asset.sha256:
                raise UpdateError('O tamanho ou SHA-256 do pacote não confere.')
            return
    raise UpdateError('O GitHub retornou redirecionamentos demais para o pacote.')


def _member_path(info):
    name = info.orig_filename.replace('\\', '/')
    parts = name[:-1].split('/') if name.endswith('/') else name.split('/')
    if any(part in ('', '.', '..') or part.rstrip(' .') != part
           or re.search(r'[<>:"|?*\x00-\x1f]', part)
           or WINDOWS_DEVICES.fullmatch(part.partition('.')[0].rstrip(' ')) for part in parts):
        raise UpdateError('O ZIP contém um caminho inválido para o Windows.')
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind not in (0, stat.S_IFREG, stat.S_IFDIR) or info.external_attr & 0x400:  # reparse point
        raise UpdateError('O ZIP contém um vínculo ou arquivo especial.')
    return tuple(parts), name.endswith('/')


def extract_package(archive, destination, tag):
    version(tag)
    required = {'AnotAI.exe', 'AnotAI.exe.config', 'AnotAI-cli.exe', 'AnotAI-cli.exe.config',
                '_internal/ui/index.html', '_internal/ui/app.js', '_internal/whisper/whisper-cli.exe',
                '_internal/models/ggml-base.bin'}
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        expanded = sum(info.file_size for info in entries)
        if len(entries) > MAX_ENTRIES or expanded > MAX_EXPANDED:
            raise UpdateError('O pacote excede o limite de arquivos ou de espaço extraído.')
        paths = {}
        actual_files = set()
        for info in entries:
            parts, is_dir = _member_path(info)
            if len(parts) == 1 and not is_dir and parts[0] not in required:
                raise UpdateError('O ZIP contém um arquivo inesperado no diretório principal.')
            key = tuple(part.casefold() for part in parts)
            if key in paths:
                raise UpdateError('O ZIP contém arquivos duplicados.')
            paths[key] = (parts, is_dir, info)
            if not is_dir:
                actual_files.add('/'.join(parts))
        if any(parent in paths and not paths[parent][1] for path in paths
               for parent in (path[:n] for n in range(1, len(path)))):
            raise UpdateError('O ZIP contém um conflito entre arquivo e diretório.')
        if not required.issubset(actual_files):
            raise UpdateError('O ZIP não contém todos os componentes do AnotAI para Windows.')
        if shutil.disk_usage(destination.parent).free < expanded:
            raise UpdateError('Espaço insuficiente para extrair a atualização.')
        destination.mkdir()
        try:
            for parts, is_dir, info in paths.values():
                target = destination.joinpath(*parts)
                if is_dir:
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as source, target.open('xb') as out:
                    shutil.copyfileobj(source, out, 1024 * 1024)
        except (OSError, RuntimeError, zipfile.BadZipFile):
            shutil.rmtree(destination, ignore_errors=True)
            raise


def stage_update(root, tag, current_version, progress=lambda _: None):
    if version(tag) <= version('v' + current_version):
        raise UpdateError('A atualização precisa ser mais recente que a versão em execução.')
    try:
        if sys.platform == 'darwin':
            return stage_mac(root, tag, progress)
        with _response(f'{API_BASE}/releases/tags/{tag}') as response:
            if response.status_code != 200:
                raise UpdateError(f'GitHub indisponível para verificar a atualização (HTTP {response.status_code}).')
            asset = verified_asset(response.json(), tag)
        root.mkdir(parents=True, exist_ok=True)
        versions = root / 'versions'
        versions.mkdir(exist_ok=True)
        if versions.resolve() != versions.absolute():
            raise UpdateError('A pasta de instalação aponta para outro local. A versão atual foi mantida.')
        if shutil.disk_usage(root).free < asset.size:
            raise UpdateError('Espaço insuficiente para baixar a atualização.')
        with tempfile.TemporaryDirectory(prefix='download-', dir=root) as folder:
            archive = Path(folder) / 'package.zip'
            _download(asset, archive, progress)
            extracted = Path(folder) / 'package'
            extract_package(archive, extracted, tag)
            staged = versions / (tag + '-' + uuid.uuid4().hex[:16])
            extracted.rename(staged)
        progress(100)
        return staged / 'AnotAI.exe'
    except requests.exceptions.SSLError as exc:
        raise UpdateError('O certificado HTTPS não pôde ser validado. A versão atual foi mantida.') from exc
    except (requests.RequestException, OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, UpdateError):
            raise
        LOG.warning('update preparation failed: %s', type(exc).__name__)
        raise UpdateError('Não foi possível baixar ou preparar a atualização. A versão atual foi mantida.') from exc


def _candidate(root, directory):
    match = re.fullmatch(f'({VERSION})-[0-9a-f]{{16}}', directory)
    if not match:
        return None
    tag = match[1]
    path = root / 'versions' / directory / 'AnotAI.exe'
    if path.is_file() and path.resolve() == path.absolute():
        return path, tag
    return None


def active_executable(root, current_version):
    try:
        directory = (root / 'active').read_text(encoding='ascii').strip()
        entry = _candidate(root, directory)
        if entry is not None and version(entry[1]) > version('v' + current_version):
            return entry[0]
    except (OSError, UnicodeError, UpdateError):
        pass
    return None


def spawn(executable, *args):
    env = {**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'}
    dll_directory = None
    if sys.platform == 'win32' and getattr(sys, 'frozen', False):
        import ctypes
        dll_directory = ctypes.windll.kernel32.SetDllDirectoryW
        dll_directory(None)
    try:
        return subprocess.Popen([str(executable), *args], cwd=executable.parent, env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        if dll_directory:
            dll_directory(getattr(sys, '_MEIPASS', None))


def valid_trial(token):
    return bool(re.fullmatch(r'[0-9a-f]{32}', token))


def mark_ready(root, executable, current_version, token):
    if sys.platform == 'darwin':
        if not valid_trial(token):
            return False
        (root / ('ready-' + token)).touch()
        return True
    entry = _candidate(root, executable.parent.name)
    if not valid_trial(token) or entry != (executable, 'v' + current_version):
        return False
    (root / ('ready-' + token)).touch()
    return True


def trial_committed(root, executable):
    try:
        return (root / 'active').read_text(encoding='ascii').strip() == executable.parent.name
    except (OSError, UnicodeError):
        return False


def restart_into(root, candidate, current_executable, timeout: float = 45):
    if sys.platform == 'darwin':
        return restart_mac(root, candidate, current_executable)
    entry = _candidate(root, candidate.parent.name)
    token = uuid.uuid4().hex
    ready = root / ('ready-' + token)
    pending = root / ('active-' + token + '.tmp')
    child = None
    try:
        if entry is None or entry[0] != candidate:
            raise OSError('Update candidate is no longer available')
        child = spawn(candidate, TRIAL_ARG, token)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if child.poll() is not None:
                break
            if ready.is_file():
                pending.write_text(candidate.parent.name + '\n', encoding='ascii')
                pending.replace(root / 'active')
                return True
            time.sleep(.1)
    except OSError as exc:
        LOG.warning('update activation failed: %s', type(exc).__name__)
    finally:
        for path in (ready, pending):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
    if child is not None and child.poll() is None:
        try:
            child.terminate()
            child.wait(timeout=5)
        except (OSError, subprocess.SubprocessError):
            LOG.warning('update trial did not shut down normally')
    try:
        spawn(current_executable, ROLLBACK_ARG)
    except OSError:
        LOG.warning('could not reopen previous executable')
    return False


def validate_mac_archive(archive):
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) > MAX_ENTRIES or sum(i.file_size for i in entries) > MAX_EXPANDED:
            raise UpdateError('O pacote excede o limite de tamanho.')
        paths = set()
        links = set()
        for entry in entries:
            name = entry.filename.rstrip('/')
            parts = name.split('/')
            if parts[0] == '__MACOSX':
                continue
            if parts[0] != 'anotAI.app' or any(p in ('', '.', '..') for p in parts) or '\\' in name:
                raise UpdateError('Caminho inválido no pacote macOS.')
            if name.casefold() in paths:
                raise UpdateError('Arquivo duplicado no pacote.')
            paths.add(name.casefold())
            kind = stat.S_IFMT(entry.external_attr >> 16)
            if kind == stat.S_IFLNK:
                target = z.read(entry).decode('utf-8')
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
                if target.startswith('/') or not resolved.startswith('anotAI.app/'):
                    raise UpdateError('Vínculo externo no pacote.')
                links.add(name)
            elif kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise UpdateError('Arquivo especial no pacote.')
        if any(n.startswith(link + '/') for link in links for n in (e.filename for e in entries)):
            raise UpdateError('Arquivo dentro de um vínculo no pacote.')
        if 'anotai.app/contents/macos/anotai' not in paths:
            raise UpdateError('Executável ausente no pacote.')


def stage_mac(root, tag, progress):
    app = Path(sys.executable).resolve().parents[2]
    if app.parent != root.parent or not os.access(app.parent, os.W_OK):
        raise UpdateError('Mova o anotAI para uma pasta gravável, como Aplicativos, e tente novamente.')
    with _response(f'{API_BASE}/releases/tags/{tag}') as response:
        response.raise_for_status()
        asset = verified_asset(response.json(), tag)
    root.mkdir(exist_ok=True)
    if root.is_symlink():
        raise UpdateError('A pasta de atualização não pode ser um vínculo.')
    folder = Path(tempfile.mkdtemp(prefix='mac-', dir=root))
    try:
        if shutil.disk_usage(root).free < asset.size + MAX_EXPANDED:
            raise UpdateError('Espaço insuficiente para preparar a atualização.')
        archive = folder / 'package.zip'
        _download(asset, archive, progress)
        validate_mac_archive(archive)
        subprocess.run(['/usr/bin/ditto', '-x', '-k', str(archive), str(folder)], check=True, capture_output=True)
        candidate = folder / 'anotAI.app'
        with (candidate / 'Contents/Info.plist').open('rb') as file:
            info = plistlib.load(file)
        if (info.get('CFBundleIdentifier') != 'com.natanmendes.anotai.python'
                or info.get('CFBundleShortVersionString') != tag[1:]):
            raise UpdateError('Identidade ou versão incorreta no pacote.')
        for item in candidate.rglob('*'):
            if item.is_symlink() and not item.resolve().is_relative_to(candidate.resolve()):
                raise UpdateError('Vínculo externo no aplicativo.')
        subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(candidate)],
                       check=True, capture_output=True, timeout=60)
        archive.unlink()
        progress(100)
        return candidate
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def restart_mac(root, candidate, current_executable):
    app = current_executable.resolve().parents[2]
    candidate = candidate.resolve()
    if candidate.name != 'anotAI.app' or not candidate.is_relative_to(root.resolve()):
        raise UpdateError('Atualização preparada inválida.')
    token = uuid.uuid4().hex
    script = root / ('install-' + token + '.sh')
    script.write_text("""#!/bin/sh
pid="$1"
candidate="$2"
app="$3"
root="$4"
token="$5"
backup="$root/previous-$token.app"
ready="$root/ready-$token"
count=0
while kill -0 "$pid" 2>/dev/null; do
  count=$((count + 1))
  [ "$count" -lt 60 ] || exit 1
  sleep 1
done
mv "$app" "$backup" || exit 1
if mv "$candidate" "$app"; then
  /usr/bin/open -n "$app" --args --anotai-update-trial "$token"
  count=0
  while [ "$count" -lt 60 ]; do
    if [ -f "$ready" ]; then
      rm -f "$ready" "$0"
      exit 0
    fi
    count=$((count + 1))
    sleep 1
  done
  /usr/bin/pkill -f "$app/Contents/MacOS/anotAI" 2>/dev/null || true
  mv "$app" "$root/failed-$token.app"
fi
mv "$backup" "$app"
/usr/bin/open -n "$app"
rm -f "$0"
""", encoding='utf-8')
    subprocess.Popen(['/bin/sh', str(script), str(os.getpid()), str(candidate), str(app), str(root), token],
                     start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env={k:v for k,v in os.environ.items() if not k.startswith(('_PYI', 'PYINSTALLER'))})
    return True
