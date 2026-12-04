"""User-side manual export. Never dispatches, reads credentials or runs FLASH on Vercel."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import re
import uuid
import zipfile


PRESETS = {"brio-wu": ("magnetoHD/BrioWu", 1), "orszag-tang": ("magnetoHD/OrszagTang", 2)}


def manual_flash_bundle(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Expected an object")
    if payload.get("source_authorized") is not True:
        raise ValueError("Confirm authorization for private cloud execution")
    owner = payload.get("owner", "")
    notebook = payload.get("notebook", "")
    dataset = payload.get("dataset", "")
    for value in (owner, notebook, dataset):
        if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,79}", value):
            raise ValueError("Invalid Kaggle identifier")
    archive = payload.get("archive", "")
    sha = payload.get("source_sha256", "")
    site = payload.get("site", "")
    if not isinstance(archive, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.tar(?:\.gz|\.bz2|\.xz)?", archive):
        raise ValueError("Use a source tar archive filename")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ValueError("Source SHA256 required")
    if not isinstance(site, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", site):
        raise ValueError("Site name required")
    preset = payload.get("preset")
    if not isinstance(preset, str) or preset not in PRESETS:
        raise ValueError("Unsupported preset")
    par = payload.get("flash_par", "")
    if not isinstance(par, str) or not par.strip() or len(par.encode("utf-8")) > 65536 or "\x00" in par:
        raise ValueError("Provide a complete flash.par (max 64 KiB)")
    ranks = payload.get("ranks", 2)
    minutes = payload.get("wall_minutes", 30)
    if type(ranks) is not int or not 1 <= ranks <= 4 or type(minutes) is not int or not 1 <= minutes <= 360:
        raise ValueError("Use 1–4 MPI ranks and 1–360 minutes")
    if payload.get("gpu", False) is not False:
        raise ValueError("GPU build is not certified")
    setup, dim = PRESETS[preset]
    job_id = str(uuid.uuid4())
    config = dict(job_id=job_id, archive=archive, source_sha256=sha, site=site,
                  setup=setup, dimension=dim, flash_par=par, ranks=ranks, wall_minutes=minutes)
    ref = owner + "/" + notebook
    metadata = dict(id=ref, title=notebook, code_file="flash_runner.py", language="python",
                    kernel_type="script", is_private=True, enable_gpu=False,
                    enable_internet=False, dataset_sources=[owner + "/" + dataset])
    runner = Path(__file__).with_name("kaggle_flash_runner.py").read_text(encoding="utf-8")
    script = runner + "\n\nif __name__ == '__main__':\n    execute(" + repr(config) + ")\n"
    guide = (
        "PRIVATE CPU ONLY; no submission has occurred. Check your Kaggle identity, quota, "
        "private dataset and current CLI first. The source must be your authorized archive "
        "with an appropriate sites/<site>/Makefile.h. No dependencies are installed by this runner.\n"
        "From this extracted directory, use one of:\n"
        f"kaggle kernels push -p ./kernel --timeout {minutes * 60} --no-run\n"
        f"kaggle kernels push -p ./kernel --timeout {minutes * 60}\n"
        "These are alternatives. Do not retry a submission without checking the provider.\n"
        "Open https://www.kaggle.com/code/" + ref + "\n"
        "Retrieve results for the version actually returned by Kaggle and verify the job ID "
        "and SHA256. A completed execution is not scientific validation.\n"
    )
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("kernel/kernel-metadata.json", json.dumps(metadata, indent=2))
        z.writestr("kernel/flash_runner.py", script)
        z.writestr("job.json", json.dumps(config, indent=2))
        z.writestr("README.txt", guide)
    return {"job_id": job_id, "state": "prepared", "billing_policy": "free_only",
            "notebook_url": "https://www.kaggle.com/code/" + ref,
            "filename": "flash-" + job_id + ".zip",
            "zip_base64": base64.b64encode(stream.getvalue()).decode("ascii")}
