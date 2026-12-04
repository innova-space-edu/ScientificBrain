"""Standalone FLASH runner for a user's own private Kaggle notebook."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tarfile
import tempfile
import time


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def unpack(archive, dest):
    # No links, devices, traversal, duplicate paths or unbounded expansion.
    seen = set()
    total = 0
    with tarfile.open(archive, "r:*") as tar:
        for n, member in enumerate(tar):
            parts = Path(member.name).parts
            if (n >= 100000 or not parts or member.name.startswith("/")
                    or ".." in parts or "\\" in member.name
                    or not (member.isdir() or member.isfile())):
                raise ValueError("Unsupported or unsafe archive member")
            target = dest.joinpath(*parts)
            if target in seen:
                raise ValueError("Duplicate archive member")
            seen.add(target)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            total += member.size
            if total > 8 * 1024**3:
                raise ValueError("Archive exceeds 8 GiB extracted limit")
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            target.chmod(0o700 if member.mode & 0o111 else 0o600)


def run_step(argv, cwd, log, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Time budget exhausted")
    print("Stage:", argv[0], flush=True)
    with log.open("ab") as stream:
        p = subprocess.Popen(argv, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT,
                             start_new_session=True)
        try:
            code = p.wait(timeout=remaining)
        except BaseException:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            raise
        if code:
            raise RuntimeError("Stage failed: " + argv[0] + " (" + str(code) + ")")


def execute(config):
    output = Path("/kaggle/working") / ("flash-" + config["job_id"])
    output.mkdir(mode=0o700, exist_ok=False)
    log = output / "execution.log"
    deadline = time.monotonic() + config["wall_minutes"] * 60
    manifest = {
        "schema_version": "0.3",
        "scientificbrain_job_id": config["job_id"],
        "solver": "flash",
        "model": "ideal-mhd",
        "execution": {"state": "failed", "provider": "kaggle", "mpi_ranks": config["ranks"]},
        "scientific_validation": {"state": "not_evaluated"},
        "reproducibility": {k: config[k] for k in ("source_sha256", "setup", "site", "dimension")},
        "artifacts": [],
    }
    try:
        for tool in ("make", "gfortran", "mpif90", "mpirun"):
            if not shutil.which(tool):
                raise RuntimeError("Missing tool: " + tool)
        if os.geteuid() == 0:
            # Only the user's Kaggle runtime, not a host service.
            os.environ["OMPI_ALLOW_RUN_AS_ROOT"] = "1"
            os.environ["OMPI_ALLOW_RUN_AS_ROOT_CONFIRM"] = "1"
        if config["ranks"] > len(os.sched_getaffinity(0)):
            raise RuntimeError("Requested MPI ranks exceed actual CPU affinity")
        candidates = list(Path("/kaggle/input").glob("*/" + config["archive"]))
        if len(candidates) != 1 or digest(candidates[0]) != config["source_sha256"]:
            raise RuntimeError("Expected exactly one matching private source archive and SHA256")
        with tempfile.TemporaryDirectory(prefix="flash-private-") as temp:
            work = Path(temp)
            unpack(candidates[0], work)
            roots = [p.parent for p in work.rglob("setup")
                     if p.is_file() and (p.parent / "source").is_dir()]
            if len(roots) != 1:
                raise RuntimeError("Expected exactly one FLASH source tree")
            root = roots[0]
            site = root / "sites" / config["site"] / "Makefile.h"
            if not site.is_file():
                raise RuntimeError("Missing compatible site Makefile.h")
            run_step([str(root / "setup"), config["setup"], "-auto",
                      "-" + str(config["dimension"]) + "d", "-site=" + config["site"]],
                     root, log, deadline)
            obj = root / "object"
            par = obj / "flash.par"
            if not par.is_file():
                raise RuntimeError("FLASH setup did not create a default flash.par")
            # Run the exact user-supplied full deck, not arbitrary shell instructions.
            par.unlink()
            par.write_text(config["flash_par"], encoding="utf-8")
            run_step(["make", "-j" + str(config["ranks"])], obj, log, deadline)
            binary = obj / "flash4"
            if not binary.is_file():
                raise RuntimeError("FLASH executable was not produced")
            run_step(["mpirun", "-np", str(config["ranks"]), str(binary)],
                     obj, log, deadline)
            # Export only native HDF5 products, never the source, object tree or binary.
            for p in obj.iterdir():
                if p.is_symlink() or not p.is_file() or not re.search(r"_hdf5_(plt_cnt|chk)_\d+$", p.name):
                    continue
                with p.open("rb") as f:
                    if f.read(8) != b"\x89HDF\r\n\x1a\n":
                        continue
                shutil.copy2(p, output / p.name)
            if not any(p.name != "execution.log" for p in output.iterdir()):
                raise RuntimeError("No recognized native HDF5 outputs")
            (output / "flash.par").write_text(config["flash_par"], encoding="utf-8")
        manifest["execution"]["state"] = "completed"
    except Exception as exc:
        manifest["execution"]["error"] = type(exc).__name__ + ": " + str(exc)
        print(manifest["execution"]["error"], flush=True)
    finally:
        for p in sorted(output.iterdir()):
            if p.is_file() and not p.is_symlink():
                manifest["artifacts"].append({"path": p.name, "size_bytes": p.stat().st_size,
                                              "sha256": digest(p)})
        (output / "scientificbrain-output.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8")
    if manifest["execution"]["state"] != "completed":
        raise SystemExit(1)
