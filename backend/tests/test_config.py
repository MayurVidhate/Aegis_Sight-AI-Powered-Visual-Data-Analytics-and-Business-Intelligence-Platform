from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _run_config_probe(env_overrides: dict[str, str] | None = None) -> dict[str, str | None]:
    """
    Executes a clean subprocess importing app.config and dumps the resolved
    settings and environment variables to JSON. Ensures complete isolation
    from pytest runner's process memory.
    """
    probe_script = """
import json
import os
from app.config import CACHE_DIR, CHROMA_DIR, settings

info = {
    "settings_cache_dir": settings.cache_dir,
    "settings_chroma_dir": settings.chroma_dir,
    "default_cache_dir": str(CACHE_DIR),
    "default_chroma_dir": str(CHROMA_DIR),
    "env_hf_home": os.environ.get("HF_HOME"),
    "env_st_home": os.environ.get("SENTENCE_TRANSFORMERS_HOME"),
    "env_torch_home": os.environ.get("TORCH_HOME"),
    "env_hf_offline": os.environ.get("HF_HUB_OFFLINE"),
    "env_tf_offline": os.environ.get("TRANSFORMERS_OFFLINE"),
    "env_telemetry": os.environ.get("ANONYMIZED_TELEMETRY"),
}
print(json.dumps(info))
"""
    env = os.environ.copy()
    # Remove any ambient safety/cache overrides for test predictability
    for k in [
        "SAFETY_CACHE_DIR",
        "SAFETY_CHROMA_DIR",
        "HF_HOME",
        "SENTENCE_TRANSFORMERS_HOME",
        "TORCH_HOME",
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
    ]:
        env.pop(k, None)

    env["PYTHONPATH"] = str(BACKEND_DIR)
    if env_overrides:
        env.update(env_overrides)

    res = subprocess.run(
        [sys.executable, "-c", probe_script],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return json.loads(res.stdout.strip())


# ==============================================================================
# CONFIGURATION SCENARIO TESTS
# ==============================================================================


def test_default_cache_dir_resolves_to_backend_data_cache():
    """1. Default cache_dir resolves to backend/data/.cache."""
    info = _run_config_probe()
    expected_cache = str(BACKEND_DIR / "data" / ".cache")
    assert info["settings_cache_dir"] == expected_cache
    assert info["default_cache_dir"] == expected_cache
    assert info["env_hf_home"] == expected_cache
    assert info["env_st_home"] == expected_cache
    assert info["env_torch_home"] == expected_cache


def test_custom_safety_cache_dir_reflected_in_settings(tmp_path: Path):
    """2. Custom SAFETY_CACHE_DIR is reflected in settings.cache_dir."""
    custom_cache = tmp_path / "custom_ml_cache"
    info = _run_config_probe({"SAFETY_CACHE_DIR": str(custom_cache)})
    assert info["settings_cache_dir"] == str(custom_cache)


def test_custom_cache_dir_used_for_ml_cache_env_vars(tmp_path: Path):
    """3. Custom cache directory is used as the default for all three ML cache env vars."""
    custom_cache = tmp_path / "custom_ml_cache"
    info = _run_config_probe({"SAFETY_CACHE_DIR": str(custom_cache)})
    assert info["env_hf_home"] == str(custom_cache)
    assert info["env_st_home"] == str(custom_cache)
    assert info["env_torch_home"] == str(custom_cache)


def test_explicit_ml_cache_env_vars_preserved(tmp_path: Path):
    """4. Explicitly configured HF_HOME, SENTENCE_TRANSFORMERS_HOME, and TORCH_HOME are preserved."""
    custom_cache = tmp_path / "custom_ml_cache"
    explicit_hf = tmp_path / "explicit_hf"
    explicit_st = tmp_path / "explicit_st"
    explicit_torch = tmp_path / "explicit_torch"

    info = _run_config_probe(
        {
            "SAFETY_CACHE_DIR": str(custom_cache),
            "HF_HOME": str(explicit_hf),
            "SENTENCE_TRANSFORMERS_HOME": str(explicit_st),
            "TORCH_HOME": str(explicit_torch),
        }
    )
    # Settings still receives custom cache
    assert info["settings_cache_dir"] == str(custom_cache)
    # Pre-existing explicit env vars are preserved by setdefault
    assert info["env_hf_home"] == str(explicit_hf)
    assert info["env_st_home"] == str(explicit_st)
    assert info["env_torch_home"] == str(explicit_torch)


def test_custom_safety_chroma_dir_reflected_in_settings(tmp_path: Path):
    """5. Custom SAFETY_CHROMA_DIR is reflected in settings.chroma_dir."""
    custom_chroma = tmp_path / "custom_chroma"
    info = _run_config_probe({"SAFETY_CHROMA_DIR": str(custom_chroma)})
    assert info["settings_chroma_dir"] == str(custom_chroma)


def test_default_chroma_dir_remains_unchanged():
    """6. Default ChromaDB directory remains unchanged."""
    info = _run_config_probe()
    expected_chroma = str(BACKEND_DIR / "data" / "chroma")
    assert info["settings_chroma_dir"] == expected_chroma
    assert info["default_chroma_dir"] == expected_chroma
