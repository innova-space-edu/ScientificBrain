"""Free-only Kaggle FLASH planning contracts. No network or credentials here."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from scientific_brain.physics_jobs import PhysicsJob

_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,99}")
MAX_GPU_MINUTES = 30 * 60
# Conservative initial platform limit, not a claim about Kaggle's session limit.
MAX_RUN_MINUTES = 6 * 60


@dataclass(frozen=True)
class KaggleBinding:
    """Only construct from authenticated, server-owned project/account records."""

    owner: str
    notebook: str
    source_dataset: str
    source_version: int
    source_authorized: bool

    def __post_init__(self):
        if not all(_SLUG.fullmatch(x) for x in (self.owner, self.notebook)):
            raise ValueError("Invalid Kaggle notebook identity")
        parts = self.source_dataset.split("/")
        if len(parts) != 2 or not all(_SLUG.fullmatch(x) for x in parts):
            raise ValueError("Invalid private source dataset identity")
        if parts[0] != self.owner or self.source_version < 1:
            raise ValueError("Source must be a versioned dataset in the connected account")
        if not self.source_authorized:
            raise ValueError("Authorized source required")

    @property
    def ref(self) -> str:
        return f"{self.owner}/{self.notebook}"

    @property
    def url(self) -> str:
        return f"https://www.kaggle.com/code/{self.ref}"


def prepare_kaggle_flash(
    job: PhysicsJob,
    binding: KaggleBinding,
    *,
    available_cpus: int,
    available_memory_gb: float,
    gpu_remaining_minutes: int | None = None,
    platform_gpu_remaining_minutes: int | None = None,
    verified_gpu_profile: bool = False,
    gpu_authorized: bool = False,
) -> dict:
    """Prepare only. Dispatch must recheck quota and reserve atomically server-side."""
    if job.solver != "flash" or job.action != "run":
        raise ValueError("Only FLASH run jobs are supported")
    r = job.resources
    if r.nodes != 1 or r.cpus > available_cpus or r.memory_gb > available_memory_gb:
        raise ValueError("Job exceeds verified single-node resources")
    if not 1 <= r.wall_minutes <= MAX_RUN_MINUTES:
        raise ValueError("Job exceeds the initial session policy")
    ranks = r.mpi_ranks or r.cpus
    if ranks > r.cpus:
        raise ValueError("MPI ranks exceed requested CPUs")
    if r.gpus:
        if r.gpus != 1 or not verified_gpu_profile or not gpu_authorized:
            raise ValueError("GPU requires a verified accelerated FLASH profile and consent")
        if gpu_remaining_minutes is None or platform_gpu_remaining_minutes is None:
            raise ValueError("GPU quota unavailable")
        if r.wall_minutes > min(MAX_GPU_MINUTES, gpu_remaining_minutes,
                                platform_gpu_remaining_minutes):
            raise ValueError("Insufficient free GPU quota")
    return {
        "schema_version": "0.1",
        "scientificbrain_job_id": job.job_id,
        "provider": "kaggle",
        "billing_policy": "free_only",
        "paid_fallback": False,
        "dispatch_state": "prepared",
        "notebook_ref": binding.ref,
        "notebook_url": binding.url,
        "source": {"dataset": binding.source_dataset, "version": binding.source_version},
        "kernel_metadata": {
            "id": binding.ref,
            "title": binding.notebook,
            "code_file": "flash_runner.py",
            "language": "python",
            "kernel_type": "script",
            "is_private": True,
            "enable_gpu": bool(r.gpus),
            "enable_internet": False,
            "dataset_sources": [binding.source_dataset],
        },
        "resources": {"mpi_ranks": ranks, "wall_minutes": r.wall_minutes},
        "output_manifest": "scientificbrain-output.json",
        "scientific_validation": {"state": "not_evaluated"},
        "job": job.model_dump(mode="json"),
    }


def version_ref(binding: KaggleBinding, version: int) -> str:
    """Use only the version observed in the provider's response, never latest."""
    if type(version) is not int or version < 1:
        raise ValueError("A confirmed Kaggle version is required")
    return f"{binding.ref}/{version}"


def validate_output_manifest(manifest: dict, *, job_id: str) -> list[str]:
    """Check job association and artifact names before trusted worker ingestion."""
    if manifest.get("scientificbrain_job_id") != job_id or manifest.get("solver") != "flash":
        raise ValueError("Output belongs to another job or solver")
    if manifest.get("execution", {}).get("state") != "completed":
        raise ValueError("Execution not completed")
    paths = []
    for artifact in manifest.get("artifacts", []):
        name = artifact.get("path")
        if not isinstance(name, str) or not name or "\\" in name or ":" in name:
            raise ValueError("Invalid output path")
        path = PurePosixPath(name)
        if path.is_absolute() or any(p in ("", ".", "..") for p in name.split("/")):
            raise ValueError("Unsafe output path")
        if name in paths:
            raise ValueError("Duplicate output path")
        paths.append(name)
    if not paths:
        raise ValueError("No scientific artifacts")
    return paths


def terminal_command_plan(job: PhysicsJob, binding: KaggleBinding, *,
                          confirmed_version: int | None = None, **verified_resources) -> dict:
    """Generate CLI argv, never execute. Worker must enforce dispatch guards."""
    import shlex

    plan = prepare_kaggle_flash(job, binding, **verified_resources)
    if plan["kernel_metadata"]["enable_gpu"]:
        raise ValueError("Manual GPU dispatch requires a certified accelerator profile")

    def step(name, argv, mutates=False):
        return {"name": name, "argv": argv, "display": shlex.join(argv),
                "requires_dispatch_guard": mutates}

    push = ["kaggle", "kernels", "push", "-p", "./kernel",
            "--timeout", str(plan["resources"]["wall_minutes"] * 60)]
    steps = [step("check_cli", ["kaggle", "--version"]),
             step("save_only", push + ["--no-run"], True),
             step("submit", push, True)]
    if confirmed_version is not None:
        ref = version_ref(binding, confirmed_version)
        steps.extend([
            step("status", ["kaggle", "kernels", "status", ref]),
            step("files", ["kaggle", "kernels", "files", ref]),
            step("retrieve", ["kaggle", "kernels", "output", ref, "-p", "./results"]),
        ])
    return {"notebook_url": binding.url, "billing_policy": "free_only",
            "execution_state": "prepared", "steps": steps,
            "confirmed_version": confirmed_version,
            "note": "Use private per-job staging and official CLI. Save and submit "
                    "are alternatives. Reconcile uncertain submissions before retry. "
                    "Validate results before import."}
