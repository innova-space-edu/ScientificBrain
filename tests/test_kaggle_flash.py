import pytest

from scientific_brain.kaggle_flash import (
    KaggleBinding, prepare_kaggle_flash, validate_output_manifest, version_ref,
)
from scientific_brain.physics_jobs import PhysicsJob


def job(**resources):
    return PhysicsJob(
        solver="flash", action="run", model="ideal-mhd", input_artifact="input/flash.par",
        parameters={"flash_setup": "magnetoHD/BrioWu"},
        resources={"cpus": 2, "memory_gb": 4, **resources},
    )


def binding():
    return KaggleBinding("researcher", "flash-lab", "researcher/flash-source", 1, True)


def plan(j, **kwargs):
    return prepare_kaggle_flash(j, binding(), available_cpus=4, available_memory_gb=8, **kwargs)


def test_private_cpu_free_plan():
    p = plan(job())
    assert p["billing_policy"] == "free_only"
    assert not p["paid_fallback"]
    assert p["kernel_metadata"]["is_private"]
    assert not p["kernel_metadata"]["enable_gpu"]
    assert not p["kernel_metadata"]["enable_internet"]
    assert p["source"]["version"] == 1
    assert p["notebook_url"] == "https://www.kaggle.com/code/researcher/flash-lab"
    assert p["dispatch_state"] == "prepared"


@pytest.mark.parametrize("resources", [
    {"nodes": 2}, {"cpus": 8}, {"memory_gb": 16}, {"mpi_ranks": 3}, {"wall_minutes": 361},
])
def test_resource_rejection(resources):
    with pytest.raises(ValueError):
        plan(job(**resources))


def test_gpu_blocked_without_profile():
    with pytest.raises(ValueError):
        plan(job(gpus=1))


@pytest.mark.parametrize("remaining,local", [(None, 60), (60, None), (20, 60), (60, 20)])
def test_gpu_quota_fail_closed(remaining, local):
    with pytest.raises(ValueError):
        plan(job(gpus=1), verified_gpu_profile=True, gpu_authorized=True,
             gpu_remaining_minutes=remaining, platform_gpu_remaining_minutes=local)


def test_gpu_explicitly_authorized_and_within_quota():
    p = plan(job(gpus=1), verified_gpu_profile=True, gpu_authorized=True,
             gpu_remaining_minutes=120, platform_gpu_remaining_minutes=120)
    assert p["kernel_metadata"]["enable_gpu"]


def test_source_authorization_and_ownership():
    with pytest.raises(ValueError):
        KaggleBinding("researcher", "flash-lab", "researcher/flash-source", 1, False)
    with pytest.raises(ValueError):
        KaggleBinding("researcher", "flash-lab", "other/flash-source", 1, True)


def test_version_pinning():
    assert version_ref(binding(), 3) == "researcher/flash-lab/3"
    with pytest.raises(ValueError):
        version_ref(binding(), 0)


def manifest(path="flash/plot.h5"):
    return {"scientificbrain_job_id": "j1", "solver": "flash",
            "execution": {"state": "completed"}, "artifacts": [{"path": path}]}


@pytest.mark.parametrize("path", ["../x", "/etc/passwd", "x/../y", "x\\y", "x//y", "C:x"])
def test_output_path_guard(path):
    with pytest.raises(ValueError):
        validate_output_manifest(manifest(path), job_id="j1")


def test_output_job_binding():
    assert validate_output_manifest(manifest(), job_id="j1") == ["flash/plot.h5"]
    with pytest.raises(ValueError):
        validate_output_manifest(manifest(), job_id="other")


def test_terminal_commands_and_version_guard():
    from scientific_brain.kaggle_flash import terminal_command_plan
    p = terminal_command_plan(job(), binding(), available_cpus=4,
                              available_memory_gb=8, confirmed_version=7)
    steps = {s["name"]: s for s in p["steps"]}
    assert steps["submit"]["argv"] == [
        "kaggle", "kernels", "push", "-p", "./kernel", "--timeout", "3600"]
    assert steps["submit"]["requires_dispatch_guard"]
    assert "--no-run" in steps["save_only"]["argv"]
    assert steps["retrieve"]["argv"] == [
        "kaggle", "kernels", "output", "researcher/flash-lab/7", "-p", "./results"]
    assert p["execution_state"] == "prepared"
    q = terminal_command_plan(job(), binding(), available_cpus=4, available_memory_gb=8)
    assert "retrieve" not in {s["name"] for s in q["steps"]}


def test_terminal_gpu_requires_certified_accelerator():
    from scientific_brain.kaggle_flash import terminal_command_plan
    with pytest.raises(ValueError):
        terminal_command_plan(job(gpus=1), binding(), available_cpus=4,
                              available_memory_gb=8, verified_gpu_profile=True,
                              gpu_authorized=True, gpu_remaining_minutes=120,
                              platform_gpu_remaining_minutes=120)
