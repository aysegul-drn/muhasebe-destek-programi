"""FAZ 4 doğrulama testleri: Paramiko SFTP atomik yükleme (.part->rename), RejectPolicy, zaman aşımı ve dosya adı güvenliği."""
import io
import uuid
import paramiko
import pytest
from app import config as C
from app.services.sftp import Remote


class _FakeSFTP:
    def __init__(self, ops, files):
        self.ops = ops
        self.files = files

    def open(self, path, mode):
        self.ops.append(("open", path, mode))
        files = self.files
        if "w" in mode:
            buf = io.BytesIO()
            orig_close = buf.close

            def _close():
                files[path] = buf.getvalue()
                orig_close()

            buf.close = _close
            return buf
        return io.BytesIO(files[path])

    def chmod(self, path, mode):
        self.ops.append(("chmod", path, mode))

    def rename(self, src, dst):
        self.ops.append(("rename", src, dst))
        self.files[dst] = self.files.pop(src)

    def remove(self, path):
        self.ops.append(("remove", path))
        self.files.pop(path, None)

    def close(self):
        self.ops.append(("sftp_close",))


class _FakeSSH:
    def __init__(self, ops, files):
        self.ops = ops
        self.files = files
        self.policy = None
        self.connect_kwargs = None
        self.loaded_host_keys = False

    def load_system_host_keys(self):
        self.loaded_host_keys = True

    def set_missing_host_key_policy(self, policy):
        self.policy = policy

    def connect(self, host, **kwargs):
        self.connect_kwargs = {"host": host, **kwargs}

    def open_sftp(self):
        return _FakeSFTP(self.ops, self.files)

    def close(self):
        self.ops.append(("ssh_close",))


def test_faz4_filename_regex_blocks_traversal():
    r = Remote()
    valid = f"{uuid.uuid4()}.json.gz"
    bad_names = [
        "../" + valid,
        f"/tmp/{valid}",
        f"{valid}\n",
        "not-a-uuid.json.gz",
        valid.upper(),
        valid + ".part",
    ]
    for bad in bad_names:
        with pytest.raises(ValueError):
            r.upload(bad, b"x")
        with pytest.raises(ValueError):
            r.download(bad)
        with pytest.raises(ValueError):
            r.delete(bad)


def test_faz4_local_atomic_upload_and_download(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", tmp_path / "sftp_sim")
    r = Remote()
    name = f"{uuid.uuid4()}.json.gz"
    payload = b"\x1f\x8btest-payload"

    r.upload(name, payload)
    assert (C.LOCAL_REMOTE_DIR / name).exists()
    assert not (C.LOCAL_REMOTE_DIR / (name + ".part")).exists()
    assert r.download(name) == payload
    assert r.delete(name) is True
    assert not (C.LOCAL_REMOTE_DIR / name).exists()


def test_faz4_paramiko_sftp_atomic_and_reject_policy(monkeypatch):
    ops, files, created = [], {}, []

    def _factory():
        c = _FakeSSH(ops, files)
        created.append(c)
        return c

    monkeypatch.setattr(paramiko, "SSHClient", _factory)
    monkeypatch.setattr(C, "SFTP_MODE", "sftp")
    monkeypatch.setattr(C, "SFTP_HOST", "sftp.example.local")
    monkeypatch.setattr(C, "SFTP_PORT", 2222)
    monkeypatch.setattr(C, "SFTP_USER", "muhasebe")
    monkeypatch.setattr(C, "SFTP_REMOTE_DIR", "/upload/muhasebe/")
    monkeypatch.setattr(C, "SFTP_HOST_KEY_POLICY", "reject")
    monkeypatch.setattr(C, "APP_ENV", "dev")

    r = Remote()
    name = f"{uuid.uuid4()}.json.gz"
    r.upload(name, b"abc123")

    ssh = created[-1]
    assert ssh.loaded_host_keys is True
    assert isinstance(ssh.policy, paramiko.RejectPolicy)
    assert ssh.connect_kwargs["timeout"] == 10
    assert ssh.connect_kwargs["banner_timeout"] == 10
    assert ssh.connect_kwargs["auth_timeout"] == 10

    target = f"/upload/muhasebe/{name}"
    part = target + ".part"
    assert ("open", part, "wb") in ops
    assert ("chmod", part, 0o600) in ops
    assert ("rename", part, target) in ops
    assert ops.index(("chmod", part, 0o600)) < ops.index(("rename", part, target))
    assert ("sftp_close",) in ops and ("ssh_close",) in ops
    assert target in files and part not in files
    assert r.download(name) == b"abc123"

    # prod ortaminda autoadd ayarlansa bile RejectPolicy zorunlu kalir
    monkeypatch.setattr(C, "APP_ENV", "prod")
    monkeypatch.setattr(C, "SFTP_HOST_KEY_POLICY", "autoadd")
    r.upload(name, b"prod-check")
    assert isinstance(created[-1].policy, paramiko.RejectPolicy)
