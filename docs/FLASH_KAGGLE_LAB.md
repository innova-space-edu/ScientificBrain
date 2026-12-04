# FLASH Simulation Lab — Kaggle Free Only (fase 1)

Academic, non-commercial use. Extend the existing PhysicsJob contract, not a separate solver stack. No FLASH source, binary, credentials or user data are included in this repository.

## Workflow
1. User authenticates in ScientificBrain and connects their own Kaggle account with official authorization; secrets remain server-side, isolated by user.
2. Resolve a private, authorized FLASH source artifact and its exact version. Verify rights for third-party cloud execution, checksum, and archive safety before copying. Never publish the source or executable as notebook output.
3. Reuse one private notebook per research project, serialize runs per notebook, record the returned immutable version and job ID. Use official Kaggle push/status/logs/output operations, not browser keep-alive or quota bypass.
4. CPU first for conventional FLASH MPI; only enable GPU for a verified accelerated build and explicit authorization. Local weekly GPU budget at most 1,800 minutes, actual provider quota can be lower. Unknown quota blocks GPU. Reserve budget atomically before dispatch; reconcile actual usage. Initial session limit six hours; use checkpoints and normal restart within provider rules. No paid fallback or Google Cloud submissions.
5. Build with pinned compiler, MPI/HDF5 and approved setup; check flash.par against setup_params. Save logs, native HDF5, checkpoints and scientificbrain-output.json. Capture failures, timeout and restart evidence. Never persist the proprietary build tree as an output.
6. Fetch results by exact notebook version into isolated Dell staging, verify job/owner, file sizes, hashes, archive safety and storage quota. Publish only authorized results with short-lived signed access, never raw host paths. Keep original results on Dell; render smaller derived artifacts in browser.
7. Separate physical validation from execution completion. Compare Brio-Wu then Orszag-Tang against references, conservation, div(B), and convergence.

## Next integration (not implemented in this phase)
- Authenticated provider binding and quota ledger (Supabase RLS), actual Kaggle client/worker, private source provisioning, runner and output ingestion; the planner alone cannot dispatch.
- Notebook URL from provider receipt; track queued/running/completed/failed and imported status. Poll logs when supported; do not claim live field progress without evidence.
- Reuse existing Scientific Tools workspace, add guided equations, units, parameters, editor, execution and result tabs. Isolated terminal only; no host shell or Docker socket for users.
- Python yt/h5py/NumPy, Matplotlib and Plotly for 1D/2D; VTK/PyVista/vtk.js for 3D. C/C++/Fortran routines in approved isolated workers for heavy processing. Result plugins use versioned input/output contracts, independent of solver.
- Do not enable production until source permissions, Kaggle connector health, authorization, end-to-end CPU run, exact-version retrieval, isolation and regression tests are verified.

## Current phase
`scientific_brain/kaggle_flash.py` is a pure planning and manifest-validation boundary. Its inputs are trusted server bindings, not arbitrary browser-supplied credentials or provider paths. Dataset version metadata is recorded but the future runner must independently verify the actual mounted source hash/version; the current kernel metadata alone does not pin it. The module intentionally has no side effects, no spending, and no production routes. 


## Terminal fallback and native automation
- Generate official CLI argv for save-only, push, status, file inventory and exact-version output retrieval. Validate installed CLI capabilities before use. Logs use the provider UI or verified API. Manual GPU is blocked until the actual accelerator profile is certified. All execution must occur in isolated per-user workspaces, under the same quota, ownership, idempotency and authorization guards as API submission. The CLI is not a workaround for provider quotas or outages.
- Use the existing Dell Python worker and systemd timers for scheduling, polling, bounded retries, quota reconciliation, result ingestion and backup verification. Keep durable job state in the existing authenticated workspace database with per-user ownership. Never blindly retry an uncertain submission.
- No n8n dependency or deployment. No additional workflow platform. Native worker automation must remain independent of browser sessions; provide manual CLI and official Kaggle UI fallback.
- This phase implements planning only; worker scheduling, UI and provider execution require subsequent integration and certification.


## Manual CPU prototype
The authenticated Scientific Tools FLASH Lab panel exports an isolated ZIP (manual fallback; no dispatch) via `flash_manual_bundle`. It contains private Kaggle metadata, a Python runner, the job configuration and instructions. It expects a user-owned private dataset with one authorized source tar archive, its SHA256, a compatible site Makefile.h, and a complete validated flash.par. The runner checks archive integrity and basic tool availability, configures Brio-Wu or Orszag-Tang, compiles and runs MPI, then exports recognized HDF5 products and a hashed manifest. It does not install dependencies, distribute source, automatically retrieve data or certify the physics. Source and compiler profile have not yet been tested against the real archive or Kaggle runtime. Use a pinned CLI release that honors versioned output retrieval; independently verify job ID and file hashes before accepting any results. Manual download is a fallback only; the planned default is direct Dell staging without a PC download.
