"""Model registry, cache checks, and the one-time download step.

Privacy design: the main app process runs with HF_HUB_OFFLINE=1 and always loads models
with local_files_only=True, so it can never reach the network. Downloads run in a
separate subprocess (`python -m video_translator.models download <key>`) that only fetches model
weights from huggingface.co. Nothing from the user's machine is ever uploaded.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .languages import LANGUAGES, Language


@dataclass(frozen=True)
class ModelSpec:
    key: str
    label: str
    repo: str
    size_gb: float
    kind: str  # "whisper" | "nllb" | "marian"
    note: str = ""


WHISPER_MODELS: list[ModelSpec] = [
    ModelSpec("distil-large-v3", "Distil-Whisper Large v3 — recommended (1.5 GB)",
              "Systran/faster-distil-whisper-large-v3", 1.5, "whisper",
              "Near large-v3 accuracy for English, several times faster."),
    ModelSpec("small.en", "Whisper Small (English) — fastest (0.5 GB)",
              "Systran/faster-whisper-small.en", 0.5, "whisper",
              "Quick drafts; makes more mistakes on names and noisy audio."),
    ModelSpec("medium.en", "Whisper Medium (English) (1.5 GB)",
              "Systran/faster-whisper-medium.en", 1.5, "whisper", ""),
    ModelSpec("large-v3", "Whisper Large v3 — most accurate, slow (3.1 GB)",
              "Systran/faster-whisper-large-v3", 3.1, "whisper", ""),
]

# Translator choices shown in the UI. NLLB-200 is one multilingual model that covers every
# target language; "opus-mt" is a placeholder resolved per language to a small dedicated model.
TRANSLATION_MODELS: list[ModelSpec] = [
    ModelSpec("nllb-600m", "NLLB-200 600M — recommended (2.5 GB)",
              "facebook/nllb-200-distilled-600M", 2.5, "nllb",
              "Meta's multilingual translator; one download covers every language."),
    ModelSpec("nllb-1.3b", "NLLB-200 1.3B — higher quality (5.5 GB)",
              "facebook/nllb-200-distilled-1.3B", 5.5, "nllb",
              "Better fluency; needs more memory and time."),
    ModelSpec("opus-mt", "OPUS-MT — small and fast (~0.3 GB per language)",
              "", 0.3, "marian",
              "Lightweight single-language model; adequate but less polished."),
]

# One concrete OPUS-MT spec per language that has one (Spanish variants share a model).
OPUS_MODELS: dict[str, ModelSpec] = {}
for _lang in LANGUAGES:
    if _lang.opus_repo:
        _short = _lang.opus_repo.rsplit("-", 1)[-1]
        OPUS_MODELS[_lang.key] = ModelSpec(
            f"opus-mt-{_short}", f"OPUS-MT en→{_short} — small and fast ({_lang.opus_gb:.1f} GB)",
            _lang.opus_repo, _lang.opus_gb, "marian")


def translators_for(lang: Language) -> list[ModelSpec]:
    """Translator choices available for a target language (concrete, downloadable specs)."""
    out = [m for m in TRANSLATION_MODELS if m.kind == "nllb"]
    if lang.key in OPUS_MODELS:
        out.append(OPUS_MODELS[lang.key])
    return out


def resolve_translator(key: str, lang: Language) -> ModelSpec:
    """Map a translator choice ("nllb-600m", "opus-mt", "opus-mt-de"…) to a concrete spec."""
    if key.startswith("opus-mt"):
        if lang.key not in OPUS_MODELS:
            raise ValueError(f"No OPUS-MT model for {lang.name}; use an NLLB translator.")
        return OPUS_MODELS[lang.key]
    return ALL_MODELS[key]


ALL_MODELS = {m.key: m for m in WHISPER_MODELS + TRANSLATION_MODELS if m.repo}
ALL_MODELS.update({m.key: m for m in OPUS_MODELS.values()})

WHISPER_PATTERNS = ["config.json", "preprocessor_config.json", "model.bin",
                    "tokenizer.json", "vocabulary.*"]
TEXT_PATTERNS = ["*.json", "*.model", "*.txt", "*.spm"]


def cache_dir() -> Path:
    from huggingface_hub import constants
    return Path(constants.HF_HUB_CACHE)


def repo_cache_folder(repo: str) -> Path:
    return cache_dir() / ("models--" + repo.replace("/", "--"))


def _snapshot_dir(repo: str) -> Optional[Path]:
    """Return the cached snapshot folder for the repo, if any (no network)."""
    folder = repo_cache_folder(repo)
    refs = folder / "refs" / "main"
    if refs.exists():
        commit = refs.read_text().strip()
        snap = folder / "snapshots" / commit
        if snap.is_dir():
            return snap
    snaps = folder / "snapshots"
    if snaps.is_dir():
        dirs = [d for d in snaps.iterdir() if d.is_dir()]
        if dirs:
            return sorted(dirs, key=lambda d: d.stat().st_mtime)[-1]
    return None


def _file_ok(p: Path) -> bool:
    try:
        return p.exists() and p.stat().st_size > 0
    except OSError:
        return False


def is_cached(spec: ModelSpec) -> bool:
    snap = _snapshot_dir(spec.repo)
    if snap is None:
        return False
    if spec.kind == "whisper":
        return all(_file_ok(snap / n) for n in ("config.json", "model.bin", "tokenizer.json"))
    has_weights = _file_ok(snap / "model.safetensors") or _file_ok(snap / "pytorch_model.bin") \
        or any(_file_ok(p) for p in snap.glob("model-*.safetensors")) \
        or any(_file_ok(p) for p in snap.glob("pytorch_model-*.bin"))
    return has_weights and _file_ok(snap / "config.json")


def local_path(spec: ModelSpec) -> Path:
    snap = _snapshot_dir(spec.repo)
    if snap is None:
        raise FileNotFoundError(f"{spec.repo} is not downloaded")
    return snap


def downloaded_bytes(repo: str) -> int:
    """Bytes present in the repo's blob folder (including partial downloads)."""
    folder = repo_cache_folder(repo) / "blobs"
    total = 0
    if folder.is_dir():
        for p in folder.iterdir():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    # hf_xet keeps partial data elsewhere; also count files in snapshots if not symlinks
    return total


# ---------------------------------------------------------------- download (subprocess)

def _download(spec: ModelSpec) -> None:
    """Runs in the download subprocess only. Fetches model files from huggingface.co."""
    from huggingface_hub import HfApi, snapshot_download
    from huggingface_hub.utils import disable_progress_bars
    disable_progress_bars()

    if spec.kind == "whisper":
        patterns = WHISPER_PATTERNS
    else:
        files = HfApi().list_repo_files(spec.repo)
        patterns = list(TEXT_PATTERNS)
        if any(f.endswith(".safetensors") for f in files):
            patterns.append("*.safetensors")
        else:
            patterns.append("pytorch_model*.bin")

    done = threading.Event()
    expected = int(spec.size_gb * 1e9)

    def reporter():
        while not done.wait(0.5):
            print(f"PROGRESS {downloaded_bytes(spec.repo)} {expected}", flush=True)

    t = threading.Thread(target=reporter, daemon=True)
    t.start()
    try:
        snapshot_download(spec.repo, allow_patterns=patterns)
    finally:
        done.set()
        t.join(timeout=1)
    print(f"PROGRESS {downloaded_bytes(spec.repo)} {expected}", flush=True)
    print("DONE", flush=True)


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "download":
        specs = []
        for key in argv[1:]:
            spec = ALL_MODELS.get(key)
            if spec is None:
                print(f"ERROR unknown model key {key}", flush=True)
                return 2
            specs.append(spec)
        os.environ.pop("HF_HUB_OFFLINE", None)
        os.environ.pop("TRANSFORMERS_OFFLINE", None)
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
        os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
        rc = 0
        for spec in specs:
            if is_cached(spec):
                print(f"Already downloaded: {spec.repo}", flush=True)
                continue
            print(f"Downloading {spec.repo} ({spec.size_gb:.1f} GB)…", flush=True)
            try:
                _download(spec)
            except Exception as e:  # noqa: BLE001
                print(f"ERROR {type(e).__name__}: {e}", flush=True)
                rc = 1
        return rc
    if len(argv) >= 1 and argv[0] == "status":
        for m in ALL_MODELS.values():
            print(f"{'READY  ' if is_cached(m) else 'MISSING'} {m.key:16s} {m.repo}")
        return 0
    print("usage: python -m video_translator.models download <model-key>... | status")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
