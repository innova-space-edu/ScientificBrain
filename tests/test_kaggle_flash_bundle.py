import base64
import io
import json
import tarfile
import zipfile

import pytest

from scientific_brain.kaggle_flash_bundle import manual_flash_bundle
from scientific_brain.kaggle_flash_runner import unpack


def payload(**changes):
    return {
        "owner": "researcher", "notebook": "flash-lab", "dataset": "flash-source",
        "archive": "FLASH4.tar.gz", "source_sha256": "a" * 64, "site": "kaggle",
        "preset": "brio-wu", "flash_par": "tmax = 0.1\n", "source_authorized": True,
        "ranks": 2, "wall_minutes": 30, **changes,
    }


def test_manual_bundle_is_private_cpu_and_valid_script():
    result = manual_flash_bundle(payload())
    assert result["state"] == "prepared"
    assert result["billing_policy"] == "free_only"
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(result["zip_base64"]))) as z:
        assert set(z.namelist()) == {"kernel/kernel-metadata.json", "kernel/flash_runner.py",
                                    "job.json", "README.txt"}
        m = json.loads(z.read("kernel/kernel-metadata.json"))
        assert m["is_private"] and not m["enable_gpu"] and not m["enable_internet"]
        assert m["dataset_sources"] == ["researcher/flash-source"]
        j = json.loads(z.read("job.json"))
        assert j["job_id"] == result["job_id"]
        assert j["setup"] == "magnetoHD/BrioWu"
        compile(z.read("kernel/flash_runner.py"), "flash_runner.py", "exec")


@pytest.mark.parametrize("changes", [
    {"source_authorized": False}, {"gpu": True}, {"owner": "../bad"},
    {"archive": "../source.tar.gz"}, {"source_sha256": "missing"},
    {"site": "../site"}, {"preset": "arbitrary"}, {"flash_par": ""},
    {"ranks": 5}, {"wall_minutes": 361}, {"ranks": True},
])
def test_manual_bundle_rejects_invalid_inputs(changes):
    with pytest.raises(ValueError):
        manual_flash_bundle(payload(**changes))


@pytest.mark.parametrize("name,kind", [("../escape", tarfile.REGTYPE),
                                      ("/absolute", tarfile.REGTYPE),
                                      ("link", tarfile.SYMTYPE)])
def test_source_archive_rejects_unsafe_members(tmp_path, name, kind):
    archive = tmp_path / "source.tar"
    with tarfile.open(archive, "w") as t:
        member = tarfile.TarInfo(name)
        member.type = kind
        if kind == tarfile.SYMTYPE:
            member.linkname = "/etc/passwd"
        t.addfile(member)
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(ValueError):
        unpack(archive, dest)


def test_source_archive_safe_file(tmp_path):
    archive = tmp_path / "source.tar"
    with tarfile.open(archive, "w") as t:
        member = tarfile.TarInfo("FLASH/setup")
        member.size = 3
        member.mode = 0o755
        t.addfile(member, io.BytesIO(b"abc"))
    dest = tmp_path / "dest"
    dest.mkdir()
    unpack(archive, dest)
    assert (dest / "FLASH/setup").read_bytes() == b"abc"
    assert (dest / "FLASH/setup").stat().st_mode & 0o100
