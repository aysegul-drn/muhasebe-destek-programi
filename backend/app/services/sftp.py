"""FAZ 4-5 - SFTP (Paramiko) + TTL + Auto-Purge. SFTP_MODE=local ile sunucusuz simülasyon."""
import os, re, stat, time
from contextlib import contextmanager
from pathlib import Path
from .. import config as C

_NAME = re.compile(r"^[0-9a-f\-]{36}\.json\.gz\Z")  # path traversal + \n engeli

def _check(name: str):
    if not _NAME.match(name):
        raise ValueError("Geçersiz dosya adı")

class Remote:
    # ---------- bağlantı ----------
    @contextmanager
    def _sftp(self):
        import paramiko
        ssh = paramiko.SSHClient()
        ssh.load_system_host_keys()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy() if C.SFTP_HOST_KEY_POLICY == "autoadd" and C.APP_ENV != "prod" else paramiko.RejectPolicy())
        ssh.connect(C.SFTP_HOST, port=C.SFTP_PORT, username=C.SFTP_USER, password=C.SFTP_PASSWORD or None,
                    key_filename=C.SFTP_KEY_FILE or None, timeout=10, banner_timeout=10, auth_timeout=10)
        try:
            s = ssh.open_sftp()
            try:
                yield s
            finally:
                s.close()
        finally:
            ssh.close()

    @property
    def local(self): return C.SFTP_MODE == "local"

    def _lp(self, name) -> Path:
        C.LOCAL_REMOTE_DIR.mkdir(parents=True, exist_ok=True)
        return C.LOCAL_REMOTE_DIR / name

    # ---------- işlemler ----------
    def upload(self, name: str, data: bytes) -> None:
        _check(name)
        if self.local:
            tmp = self._lp(name + ".part"); tmp.write_bytes(data); os.chmod(tmp, 0o600); os.replace(tmp, self._lp(name)); return
        with self._sftp() as s:
            p = f"{C.SFTP_REMOTE_DIR.rstrip('/')}/{name}"
            with s.open(p + ".part", "wb") as f: f.write(data)
            s.chmod(p + ".part", 0o600); s.rename(p + ".part", p)     # atomik yayın

    def download(self, name: str) -> bytes:
        _check(name)
        if self.local: return self._lp(name).read_bytes()
        with self._sftp() as s, s.open(f"{C.SFTP_REMOTE_DIR.rstrip('/')}/{name}", "rb") as f:
            return f.read()

    def delete(self, name: str) -> bool:
        _check(name)
        try:
            if self.local: self._lp(name).unlink()
            else:
                with self._sftp() as s: s.remove(f"{C.SFTP_REMOTE_DIR.rstrip('/')}/{name}")
            return True
        except (FileNotFoundError, OSError):
            return False

    def purge_expired(self, ttl_minutes: int) -> list[str]:
        """TTL'i dolan dosyaları kalıcı siler. Arka plan döngüsü çağırır."""
        limit, gone = time.time() - ttl_minutes * 60, []
        if self.local:
            C.LOCAL_REMOTE_DIR.mkdir(parents=True, exist_ok=True)
            for p in C.LOCAL_REMOTE_DIR.iterdir():
                if p.is_file() and p.stat().st_mtime < limit: p.unlink(missing_ok=True); gone.append(p.name)
            return gone
        with self._sftp() as s:
            rdir = C.SFTP_REMOTE_DIR.rstrip("/")
            for a in s.listdir_attr(rdir):
                if a.st_mtime is not None and a.st_mtime < limit and (a.st_mode is None or stat.S_ISREG(a.st_mode)):
                    s.remove(f"{rdir}/{a.filename}"); gone.append(a.filename)
        return gone

    def tamper(self, name: str) -> None:   # yalnızca dev/pentest simülasyonu
        _check(name)
        if not self.local: raise RuntimeError("Sadece local modda")
        b = bytearray(self._lp(name).read_bytes()); b[len(b) // 2] ^= 0xFF; self._lp(name).write_bytes(bytes(b))

remote = Remote()
