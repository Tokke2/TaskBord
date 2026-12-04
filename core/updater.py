# Copyright © Rickard Längkvist, 2025–2026
"""
updater.py — Ledgebord: "🔄 Sök ny version" (uppdatering inifrån appen).

Hämtar en verifierad commit från uppdateringsbranchen och jämför filinnehåll.

Säkerhet / regler:
  * Hämtar BARA från api.github.com / codeload.github.com över https.
  * Rör ALDRIG ``js/`` (uppgifter, inställningar, Google-koppling) eller ``data/``
    (loggar, backuper). Skriver inget utanför appmappen.
  * Alla .py/.pyw i releasen kompileras FÖRE installation — en trasig release kan
    inte skriva över en fungerande app.
  * Ersatta filer sparas i ``data/backups/app-update/<tid>/`` (kan återställas), och
    om något går fel under skrivningen rullas redan ersatta filer tillbaka.
  * Bara kända programfiler som inte längre finns i branchen kan tas bort.
  * Källan är den konfigurerade uppdateringsbranchen, aldrig main eller senaste release.
    Git-arbetskopior uppdateras inte av appen.

Allt utom ``schedule_restart`` är ren Python utan Qt och testas i
``tester/updater_test.py``.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

logger = logging.getLogger("Updater")
LOG_PREFIX = "[UPDATE]"

GITHUB_REPO = "Tokke2/TaskBord"
UPDATE_BRANCH = "arena/5502c203-taskbord"
BRANCH_API = f"https://api.github.com/repos/{GITHUB_REPO}/branches/{UPDATE_BRANCH.replace('/', '%2F')}"

ALLOWED_HOSTS = frozenset({"api.github.com", "codeload.github.com", "github.com"})
USER_AGENT = "Ledgebord-updater"

MAX_ZIP_BYTES = 40 * 1024 * 1024
MAX_UNPACKED_BYTES = 120 * 1024 * 1024
MAX_FILES = 3000

# Översta mappar/filer som ALDRIG uppdateras eller rörs
PROTECTED_TOP = frozenset({"js", "data", "loggar", ".git", "__pycache__", ".venv", "venv"})
SKIP_SUFFIXES = (".pyc", ".pyo")
RESTART_DELAY_SEC = 6

# Filer som tagits bort i en release raderas även lokalt. Vilka filer som är programfiler vet vi från
# data/installed_files.json (listan över filerna den senaste installationen/kontrollen lade dit). Innan den finns:
# bara filer som bevisligen funnits i äldre releaser och sedan tagits bort ur repot.
MANIFEST_NAME = "installed_files.json"
LEGACY_REMOVED = (
    "STARTA_TASKBORD.command", "TaskBord-Thunderbird.xpi", "core/app_icon.py", "core/rules.py",
    "icon/app.ico", "tester/rules_test.py", "ui/rules_dialog.py",
)
MAX_REMOVE_ABS = 25          # skydd: fler än så här (och > 40 % av alla kända) tas inte bort automatiskt
MAX_REMOVE_FRACTION = 0.4


class UpdateError(Exception):
    """Fel med ett meddelande som kan visas för användaren (svenska)."""


@dataclass
class UpdateInfo:
    tag: str = ""
    name: str = ""
    published_at: str = ""
    html_url: str = ""
    commit: str = ""                       # från zip-kommentaren (om GitHub skickar den)
    files: Dict[str, bytes] = field(default_factory=dict, repr=False)
    changed: List[str] = field(default_factory=list)   # nya + ändrade
    new_files: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)   # filer som releasen inte längre har och som tas bort lokalt
    requirements_changed: bool = False

    @property
    def up_to_date(self) -> bool:
        return not self.changed and not self.removed


# ---------------------------------------------------------------------------
# Nätverk (endast GitHub, endast https)
# ---------------------------------------------------------------------------

class _HostCheckRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check_url(url: str) -> None:
    from urllib.parse import urlparse

    p = urlparse(url)
    if p.scheme != "https" or (p.hostname or "").lower() not in ALLOWED_HOSTS:
        raise UpdateError(f"Ogiltig nedladdningsadress ({p.hostname}) — avbryter.")


def _http_get(url: str, max_bytes: int, timeout: float = 20.0,
              accept: str = "*/*",
              progress: Optional[Callable[[int, int], None]] = None) -> bytes:
    _check_url(url)
    opener = urllib.request.build_opener(_HostCheckRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    try:
        with opener.open(req, timeout=timeout) as resp:
            try:
                total = int(resp.headers.get("Content-Length") or 0)
            except (TypeError, ValueError):
                total = 0
            buf = bytearray()
            while True:
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > max_bytes:
                    break
                if progress is not None:
                    progress(len(buf), total)   # kan kasta UpdateError (avbrutet)
            data = bytes(buf)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("Hittade inte den angivna branchen eller dess arkiv på GitHub.") from e
        if e.code in (403, 429):
            raise UpdateError("GitHub nekade förfrågan (för många anrop?). Försök igen om en stund.") from e
        raise UpdateError(f"GitHub svarade med fel {e.code}.") from e
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise UpdateError("Kunde inte nå GitHub. Kontrollera internetanslutningen.") from e
    if len(data) > max_bytes:
        raise UpdateError("Nedladdningen var större än väntat — avbryter.")
    return data


def fetch_update_branch(http_get: Callable[..., bytes] = _http_get) -> Dict[str, str]:
    """Hämta exakt branch och lås nedladdningen till dess commit. Ingen fallback."""
    raw = http_get(BRANCH_API, 2 * 1024 * 1024, accept="application/vnd.github+json")
    try:
        meta = json.loads(raw)
        commit = meta["commit"]["sha"]
        if meta["name"] != UPDATE_BRANCH or len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
            raise ValueError("fel branch eller commit")
    except (ValueError, TypeError, KeyError) as exc:
        raise UpdateError("Kunde inte verifiera uppdateringsbranchen. Ingen uppdatering installerades.") from exc
    return {
        "tag": UPDATE_BRANCH,
        "name": UPDATE_BRANCH,
        "published_at": "",
        "html_url": f"https://github.com/{GITHUB_REPO}/tree/{commit}",
        "zip_url": f"https://api.github.com/repos/{GITHUB_REPO}/zipball/{commit}",
        "commit": commit,
    }


def _assert_update_checkout(app_dir: Path) -> None:
    # Git-checkouts administreras via git, inte genom att skriva över arbetskopian.
    if any((p / ".git").exists() for p in (app_dir.resolve(), *app_dir.resolve().parents)):
        raise UpdateError("Appuppdatering är avstängd i Git-arbetskopior. Uppdatera via Git på rätt branch.")


# ---------------------------------------------------------------------------
# Zip → filer (säker uppackning i minnet)
# ---------------------------------------------------------------------------

def _safe_rel(name: str) -> Optional[str]:
    """Gör zip-namn till säker relativ sökväg (None = hoppa över)."""
    name = name.replace("\\", "/")
    if name.endswith("/"):
        return None
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts:
        return None
    if any(p.endswith((".", " ")) or ":" in p for p in parts):
        raise UpdateError(f"Osäker sökväg i releasen: {name!r} — avbryter.")
    return "/".join(parts)


def read_release_zip(zip_bytes: bytes) -> Tuple[Dict[str, bytes], str]:
    """Returnerar ({relativ sökväg: innehåll}, commit-id ur zip-kommentaren)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise UpdateError("Nedladdningen var inte en giltig zip-fil.") from e
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES:
        raise UpdateError("Releasen innehåller för många filer — avbryter.")
    if sum(i.file_size for i in infos) > MAX_UNPACKED_BYTES:
        raise UpdateError("Releasen är större än väntat — avbryter.")
    # GitHub lägger allt under EN toppmapp (Tokke2-TaskBord-<sha>/) — ta bort den.
    tops = {(_safe_rel(i.filename) or "").split("/")[0] for i in infos}
    strip = len(tops) == 1 and all("/" in (_safe_rel(i.filename) or "") for i in infos)
    files: Dict[str, bytes] = {}
    for i in infos:
        rel = _safe_rel(i.filename)
        if rel is None:
            continue
        if strip:
            rel = rel.split("/", 1)[1]
        top = rel.split("/")[0]
        if top in PROTECTED_TOP or "__pycache__" in rel.split("/") or rel.endswith(SKIP_SUFFIXES):
            continue
        files[rel] = zf.read(i)
    commit = ""
    try:
        commit = (zf.comment or b"").decode("ascii", "ignore").strip()[:40]
    except Exception:
        pass
    if not files:
        raise UpdateError("Releasen var tom.")
    return files, commit


# ---------------------------------------------------------------------------
# Jämförelse, validering, installation
# ---------------------------------------------------------------------------

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compare(app_dir: Path, files: Dict[str, bytes]) -> Tuple[List[str], List[str]]:
    """(ändrade+nya, bara nya). Radslut (CRLF/LF) räknas inte som ändring."""
    changed: List[str] = []
    new: List[str] = []
    for rel in sorted(files):
        target = Path(app_dir, *rel.split("/"))
        if not target.is_file():
            changed.append(rel)
            new.append(rel)
            continue
        try:
            local = target.read_bytes()
        except OSError:
            changed.append(rel)
            continue
        if _sha(local) == _sha(files[rel]):
            continue
        if rel.endswith((".py", ".pyw", ".md", ".txt", ".bat", ".ps1", ".json", ".js", ".html")):
            if local.replace(b"\r\n", b"\n") == files[rel].replace(b"\r\n", b"\n"):
                continue
        changed.append(rel)
    return changed, new


def manifest_path(app_dir: Path) -> Path:
    return Path(app_dir) / "data" / MANIFEST_NAME


def read_manifest(app_dir: Path) -> List[str]:
    """Filerna som den senaste installationen/kontrollen känner till som programfiler (tom lista om manifest saknas)."""
    try:
        data = json.loads(manifest_path(app_dir).read_text(encoding="utf-8"))
        return [str(x) for x in data.get("files", []) if isinstance(x, str)]
    except (OSError, ValueError, AttributeError):
        return []


def write_manifest(app_dir: Path, files: Iterable[str], tag: str = "", commit: str = "") -> bool:
    """Spara listan över programfiler (de som releasen innehåller). Skriver bara inuti data/."""
    try:
        p = manifest_path(app_dir)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({
            "tag": tag, "commit": commit, "stamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "files": sorted(set(files)),
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)
        return True
    except OSError as e:
        logger.warning(f"{LOG_PREFIX} kunde inte skriva {MANIFEST_NAME}: {e}")
        return False


def seed_manifest(app_dir: Path, info: "UpdateInfo") -> bool:
    """
    Är installationen redan identisk med releasen (inget att uppdatera) och manifest saknas, så vet vi säkert vilka
    filer som är programfiler → skriv manifestet nu, så att framtida borttagningar i releaser kan följas.
    """
    if info.changed or info.removed or manifest_path(app_dir).exists():
        return False
    return write_manifest(app_dir, info.files, info.tag, info.commit)


def _removable(app_dir: Path, rel: str) -> Optional[Path]:
    """Sökvägen till filen om den får raderas (inuti appmappen, inte skyddad, inte cache) annars None."""
    parts = [p for p in str(rel).replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." or ":" in p for p in parts) or parts[0] in PROTECTED_TOP \
            or "__pycache__" in parts or parts[-1].endswith(SKIP_SUFFIXES):
        return None
    target = Path(app_dir, *parts)
    try:
        target.resolve().relative_to(Path(app_dir).resolve())
    except (ValueError, OSError):
        return None
    return target if target.is_file() else None


def find_removed(app_dir: Path, files: Dict[str, bytes]) -> List[str]:
    """
    Lokala programfiler som releasen inte längre innehåller. Känner igen dem via manifestet (+ den fasta listan över
    filer som tagits bort ur repot tidigare). Rör aldrig js/, data/, .git, venv. Orimligt många (> 25 och > 40 % av
    alla kända) tas INTE bort — då är det troligare att releasen är trasig än att så mycket är borttaget.
    """
    known = set(read_manifest(app_dir)) | set(LEGACY_REMOVED)
    out = [rel for rel in sorted(known) if rel not in files and _removable(app_dir, rel) is not None]
    base = max(len(read_manifest(app_dir)), 1)
    if len(out) > MAX_REMOVE_ABS and len(out) > MAX_REMOVE_FRACTION * base:
        logger.warning(f"{LOG_PREFIX} {len(out)} filer skulle tas bort ({base} kända) — för många, hoppar över borttagningen")
        return []
    return out


def validate(files: Dict[str, bytes], changed: List[str]) -> List[str]:
    """Kompilera alla nya/ändrade Python-filer. Returnerar felmeddelanden (tom = OK)."""
    errors: List[str] = []
    for rel in changed:
        if rel.endswith((".py", ".pyw")):
            try:
                compile(files[rel], rel, "exec")
            except SyntaxError as e:
                errors.append(f"{rel}: rad {e.lineno}: {e.msg}")
            except Exception as e:  # pragma: no cover
                errors.append(f"{rel}: {e}")
    return errors


ProgressCb = Callable[[str, int, int], None]   # (fas, klart, totalt)


def phase_text(phase: str, done: int = 0, total: int = 0) -> str:
    """Svensk text för en förloppsfas (visas i förloppsfönstret)."""
    if phase == "release":
        return "Kontaktar GitHub…"
    if phase == "download":
        mb = done / (1024 * 1024)
        if total > 0:
            return f"Hämtar uppdateringen… {mb:.1f} av {total / (1024 * 1024):.1f} MB"
        return f"Hämtar uppdateringen… {mb:.1f} MB"
    if phase == "compare":
        return "Jämför filer med din installation…"
    if phase == "validate":
        return "Kontrollerar att koden är hel…"
    if phase == "save":
        return "Sparar dina uppgifter först…"
    if phase == "install":
        return f"Installerar filer… {done} av {total}"
    if phase == "done":
        return "Klart!"
    return "Arbetar…"


def fingerprint(info: "UpdateInfo") -> str:
    """Kort ID för just den här uppsättningen ändringar (för att inte tjata om samma uppdatering)."""
    h = hashlib.sha256()
    for rel in sorted(info.changed):
        h.update(rel.encode("utf-8"))
        h.update(_sha(info.files.get(rel, b"")).encode("ascii"))
    for rel in sorted(getattr(info, "removed", []) or []):
        h.update(b"-" + rel.encode("utf-8"))
    return h.hexdigest()[:16]


CHECK_INTERVAL_SEC = 12 * 3600  # automatisk koll: 2 gånger per dygn


def check_due(last_check: float, now: Optional[float] = None,
              interval_sec: float = CHECK_INTERVAL_SEC) -> bool:
    """Har det gått minst ``interval_sec`` sedan senaste lyckade kollen? (klockhopp bakåt räknas som 'dags')."""
    now = time.time() if now is None else now
    if last_check <= 0 or last_check > now:
        return True
    return (now - last_check) >= interval_sec


def check_for_update(
    app_dir: Path,
    http_get: Callable[..., bytes] = _http_get,
    progress: Optional[ProgressCb] = None,
) -> UpdateInfo:
    """Jämför appfilerna mot en verifierad commit från uppdateringsbranchen."""
    app_dir = Path(app_dir)
    _assert_update_checkout(app_dir)
    _p: ProgressCb = progress or (lambda *_a: None)
    _p("release", 0, 0)
    meta = fetch_update_branch(http_get)
    if not meta["zip_url"]:
        raise UpdateError("Releasen saknar nedladdningsbar källkod.")
    _p("download", 0, 0)
    if progress is not None:
        zip_bytes = http_get(
            meta["zip_url"], MAX_ZIP_BYTES, timeout=60.0,
            progress=lambda d, t: _p("download", d, t),
        )
    else:
        zip_bytes = http_get(meta["zip_url"], MAX_ZIP_BYTES, timeout=60.0)
    _p("compare", 0, 0)
    files, archive_commit = read_release_zip(zip_bytes)
    commit = meta["commit"]
    if archive_commit != commit:
        raise UpdateError("Arkivet matchar inte uppdateringsbranchens verifierade commit.")
    changed, new = compare(app_dir, files)
    removed = find_removed(app_dir, files)
    _p("validate", 0, 0)
    errors = validate(files, changed)
    if errors:
        raise UpdateError(
            "Releasen innehåller Python-fel och installeras inte:\n  " + "\n  ".join(errors[:5])
        )
    return UpdateInfo(
        tag=meta["tag"], name=meta["name"], published_at=meta["published_at"],
        html_url=meta["html_url"], commit=commit, files=files, changed=changed,
        new_files=new, removed=removed,
        requirements_changed=any(r.startswith("requirements") for r in changed),
    )


def _watchdog():
    """core/update_watchdog.py (heter ``core.update_watchdog`` eller ``update_watchdog`` beroende på sys.path)."""
    try:
        from core import update_watchdog as w
    except ImportError:
        import update_watchdog as w  # type: ignore[no-redef]
    return w


def apply_update(app_dir: Path, info: UpdateInfo,
                 progress: Optional[ProgressCb] = None) -> Path:
    """
    Installera ``info.changed``. Returnerar backupmappen med de ersatta filerna.
    Vid fel rullas allt tillbaka och UpdateError kastas.
    """
    app_dir = Path(app_dir)
    _assert_update_checkout(app_dir)
    if not info.changed and not info.removed:
        raise UpdateError("Inget att uppdatera.")
    app_dir = app_dir.resolve()
    for rel in (*info.changed, *info.removed):
        if _safe_rel(rel) != rel or rel.split('/')[0].casefold() in PROTECTED_TOP:
            raise UpdateError(f"Otillåten uppdateringssökväg: {rel}")
        target = app_dir / rel
        if target.resolve() != target or any(part.is_symlink() for part in (target, *target.parents) if part != app_dir):
            raise UpdateError(f"Uppdateringen får inte följa länkar: {rel}")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_parent = app_dir / "data" / "backups" / "app-update"
    if backup_parent.resolve() != backup_parent:
        raise UpdateError("Säkerhetskopians sökväg får inte vara en länk.")
    try:
        backup_parent.mkdir(parents=True, exist_ok=True)
        backup_root = Path(tempfile.mkdtemp(prefix=stamp + "-", dir=backup_parent))
    except OSError as exc:
        raise UpdateError("Kunde inte skapa en säkerhetskopia. Inga programfiler ändrades.") from exc
    written: List[Tuple[Path, bool]] = []   # (sökväg, fanns innan)
    _p: ProgressCb = progress or (lambda *_a: None)
    total = len(info.changed) + len(info.removed)
    removed_done: List[Path] = []           # borttagna filer (finns i backupen → kan läggas tillbaka)
    # Väktaren (self-healing): en kopia av den NUVARANDE, fungerande koden läggs i backupen INNAN
    # något byts, så att den inte påverkas om den nya koden är trasig.
    try:
        guard = _watchdog()
        if not guard.copy_self_to(backup_root):
            raise OSError("återställningsväktaren kunde inte kopieras")
    except Exception as exc:
        raise UpdateError("Kunde inte förbereda återställning. Inga programfiler ändrades.") from exc
    try:
        for i, rel in enumerate(info.changed, 1):
            _p("install", i - 1, total)
            target = Path(app_dir, *rel.split("/"))
            existed = target.is_file()
            if existed:
                bk = Path(backup_root, *rel.split("/"))
                bk.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, bk)
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
                tmp = Path(output.name)
                try:
                    output.write(info.files[rel])
                    output.close()
                    if existed:
                        shutil.copymode(target, tmp)
                    os.replace(tmp, target)
                finally:
                    output.close()
                    tmp.unlink(missing_ok=True)
            written.append((target, existed))
        # Filer som releasen inte längre har: kopiera till backupen, radera, städa tomma mappar
        for j, rel in enumerate(info.removed, 1):
            _p("install", len(info.changed) + j - 1, total)
            target = _removable(app_dir, rel)
            if target is None:
                continue
            bk = Path(backup_root, *rel.split("/"))
            bk.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, bk)
            target.unlink()
            removed_done.append(target)
            parent = target.parent
            while parent != app_dir and app_dir in parent.parents and parent.is_dir():
                shutil.rmtree(parent / "__pycache__", ignore_errors=True)
                if any(parent.iterdir()):
                    break
                parent.rmdir()
                parent = parent.parent
        guard.write_manifest(backup_root, {
            "tag": info.tag, "commit": info.commit, "fingerprint": fingerprint(info),
            "stamp": stamp,
            "replaced": ([t.relative_to(app_dir).as_posix() for t, existed in written if existed]
                         + [t.relative_to(app_dir).as_posix() for t in removed_done]),   # borttagna återställs ur backupen
            "removed": [t.relative_to(app_dir).as_posix() for t in removed_done],
            "new": [t.relative_to(app_dir).as_posix() for t, existed in written if not existed],
        })
    except Exception as e:
        logger.error(f"{LOG_PREFIX} installation misslyckades: {e} — rullar tillbaka")
        rollback(app_dir, backup_root, written, removed_done)
        raise UpdateError(f"Installationen misslyckades och återställning försöktes: {e}") from e
    _p("done", total, total)
    try:
        (backup_root / "UPPDATERING.txt").write_text(
            f"Release {info.tag} ({info.commit})\n"
            f"Ändrade/nya filer: {len(info.changed)}\n" + "\n".join(info.changed) + "\n"
            + (f"\nBorttagna filer (releasen har dem inte längre): {len(removed_done)}\n"
               + "\n".join(t.relative_to(app_dir).as_posix() for t in removed_done) + "\n" if removed_done else ""),
            encoding="utf-8",
        )
    except OSError:
        pass
    write_manifest(app_dir, info.files, info.tag, info.commit)     # nästa uppdatering vet vilka filer som är programfiler
    logger.info(f"{LOG_PREFIX} uppdaterade {len(info.changed)} filer, tog bort {len(removed_done)} (backup: {backup_root})")
    return backup_root


def rollback(app_dir: Path, backup_root: Path, written: List[Tuple[Path, bool]],
             removed: Optional[List[Path]] = None) -> None:
    for target in reversed(removed or []):            # lägg tillbaka borttagna filer ur backupen
        try:
            rel = target.relative_to(app_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(backup_root, *rel.parts), target)
        except Exception as e:  # pragma: no cover
            logger.error(f"{LOG_PREFIX} återställning av {target} misslyckades: {e}")
    for target, existed in reversed(written):
        try:
            if existed:
                rel = target.relative_to(app_dir)
                shutil.copy2(Path(backup_root, *rel.parts), target)
            elif target.exists():
                target.unlink()
        except Exception as e:  # pragma: no cover
            logger.error(f"{LOG_PREFIX} återställning av {target} misslyckades: {e}")


def restore_backup(app_dir: Path, backup_dir: Path) -> int:
    """Lägg tillbaka filerna från en backupmapp (manuell ångra). Returnerar antal."""
    n = 0
    backup_dir = Path(backup_dir)
    for p in backup_dir.rglob("*"):
        if p.is_file() and p.name not in ("UPPDATERING.txt", "manifest.json", "watchdog.py"):
            rel = p.relative_to(backup_dir)
            dst = Path(app_dir, *rel.parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
            n += 1
    return n


# ---------------------------------------------------------------------------
# Omstart
# ---------------------------------------------------------------------------

_RESTART_PROGRAM = (
    "import sys, time, subprocess\n"
    "time.sleep(float(sys.argv[1]))\n"
    "kw = {'cwd': sys.argv[3], 'close_fds': True}\n"
    "if sys.platform == 'win32':\n"
    "    kw['creationflags'] = 0x00000008 | 0x00000200 | 0x08000000\n"
    "else:\n"
    "    kw['start_new_session'] = True\n"
    "subprocess.Popen([sys.executable, sys.argv[2]], **kw)\n"
)


def restart_command(app_dir: Path, delay_sec: int = RESTART_DELAY_SEC) -> List[str]:
    """
    Kommando som väntar ``delay_sec`` s och sedan startar appen (pythonw på Windows).

    Hjälparen är ett litet Python-program (``python -c``), INTE ``cmd /c "… start "" …"``:
    Python citerar de inre citattecknen som ``\\"`` och cmd.exe förstår inte det — ``start`` fick då
    en bakstreck som program och Windows svarade "Det går inte att hitta '\\'" (appen startade
    aldrig om efter en uppdatering). Inga citattecken-trick, inga beroenden av cmd.
    """
    exe = _pythonw(sys.executable)
    script = Path(app_dir) / "main.pyw"
    if not script.is_file():
        script = Path(app_dir) / "main.py"
    return [exe, "-c", _RESTART_PROGRAM, str(int(delay_sec)), str(script), str(app_dir)]


def _pythonw(exe: str) -> str:
    if exe.lower().endswith("python.exe"):
        pw = Path(exe).with_name("pythonw.exe")
        if pw.is_file():
            return str(pw)
    return exe


def schedule_restart(app_dir: Path, delay_sec: int = RESTART_DELAY_SEC,
                     backup_root: Optional[Path] = None) -> bool:
    """
    Starta en frikopplad hjälpare som startar om appen när den här har avslutats.

    Med ``backup_root`` (från ``apply_update``) är hjälparen VÄKTAREN: den startar den uppdaterade
    appen och återställer filerna från backupen om appen inte kommit igång inom 60 s
    (se core/update_watchdog.py). Utan backup används den enkla omstartaren.
    """
    try:
        kwargs: Dict[str, object] = {"cwd": str(app_dir), "close_fds": True}
        if sys.platform == "win32":
            kwargs["creationflags"] = (
                getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            )
        else:
            kwargs["start_new_session"] = True
        cmd: Optional[List[str]] = None
        if backup_root is not None:
            try:
                w = _watchdog()
                bk = Path(backup_root)
                if (bk / w.WATCHDOG_COPY_NAME).is_file() and (bk / w.MANIFEST_NAME).is_file():
                    script = Path(app_dir) / "main.pyw"
                    if not script.is_file():
                        script = Path(app_dir) / "main.py"
                    meta = json.loads((bk / w.MANIFEST_NAME).read_text(encoding="utf-8"))
                    if w.write_pending(Path(app_dir), {
                        "backup": str(bk), "tag": meta.get("tag", ""), "commit": meta.get("commit", ""),
                        "fingerprint": meta.get("fingerprint", ""),
                    }):
                        cmd = w.guard_command(Path(app_dir), bk, _pythonw(sys.executable), script, delay_sec)
            except Exception as e:
                logger.warning(f"{LOG_PREFIX} väktaren kunde inte förberedas ({e}) — vanlig omstart")
        if cmd is None:
            cmd = restart_command(app_dir, delay_sec)
        else:
            logger.info(f"{LOG_PREFIX} omstart med väktare (återställer vid uteblivet start, backup {backup_root})")
        subprocess.Popen(cmd, **kwargs)  # type: ignore[arg-type]
        return True
    except Exception as e:
        logger.error(f"{LOG_PREFIX} kunde inte schemalägga omstart: {e}")
        return False


def describe(info: UpdateInfo, max_files: int = 12) -> str:
    """Kort svensk sammanfattning för dialogen."""
    lines = [
        f"Branch {info.tag or '?'}" + (f" (commit {info.commit[:7]})" if info.commit else ""),
        f"{len(info.changed)} fil(er) skiljer sig från din installation"
        + (f", varav {len(info.new_files)} nya." if info.new_files else "."),
        "",
    ]
    lines += [f"  • {r}" for r in info.changed[:max_files]]
    if len(info.changed) > max_files:
        lines.append(f"  … och {len(info.changed) - max_files} till")
    if info.removed:
        lines += ["", f"{len(info.removed)} gammal(a) fil(er) som releasen inte längre har tas bort (backas upp först):"]
        lines += [f"  – {r}" for r in info.removed[:5]]
        if len(info.removed) > 5:
            lines.append(f"  … och {len(info.removed) - 5} till")
    return "\n".join(lines)
