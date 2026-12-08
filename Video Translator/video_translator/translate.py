"""Local English→target-language translation with NLLB-200 or OPUS-MT via transformers. No network."""
from __future__ import annotations

from typing import Callable

from .languages import Language
from .media import Cancelled
from .models import ModelSpec, local_path


def _pick_device():
    import torch
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


class Translator:
    def __init__(self, spec: ModelSpec, lang: Language, log: Callable[[str], None]):
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        from transformers.utils import logging as hf_logging
        hf_logging.set_verbosity_error()
        hf_logging.disable_progress_bar()

        self.spec = spec
        path = str(local_path(spec))
        log(f"Loading translation model ({spec.key}) for {lang.name}…")
        if spec.kind == "nllb":
            self.tokenizer = AutoTokenizer.from_pretrained(path, src_lang="eng_Latn", local_files_only=True)
            self.forced_bos = self.tokenizer.convert_tokens_to_ids(lang.nllb)
            if self.forced_bos == self.tokenizer.unk_token_id:
                raise RuntimeError(f"Translation model does not know language code {lang.nllb}")
        else:
            self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
            self.forced_bos = None
        self.device = _pick_device()
        try:
            self.model = AutoModelForSeq2SeqLM.from_pretrained(path, local_files_only=True,
                                                               dtype=torch.float32)
        except TypeError:  # transformers < 4.56 spells it torch_dtype
            self.model = AutoModelForSeq2SeqLM.from_pretrained(path, local_files_only=True,
                                                               torch_dtype=torch.float32)
        self.model.to(self.device).eval()
        log(f"Translation running on {'Apple GPU (MPS)' if self.device.type == 'mps' else 'CPU'}.")

    def translate(self, texts: list[str], progress: Callable[[float], None],
                  is_cancelled: Callable[[], bool], batch_size: int = 8) -> list[str]:
        import torch

        out: list[str] = [""] * len(texts)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        done = 0
        for b in range(0, len(order), batch_size):
            if is_cancelled():
                raise Cancelled()
            idx = order[b:b + batch_size]
            batch = [texts[i] for i in idx]
            enc = self.tokenizer(batch, return_tensors="pt", padding=True, truncation=True, max_length=400)
            enc = {k: v.to(self.device) for k, v in enc.items()}
            in_len = int(enc["input_ids"].shape[1])
            gen_kwargs = dict(num_beams=4, max_new_tokens=min(512, int(in_len * 2) + 16),
                              length_penalty=1.0)
            if self.forced_bos is not None:
                gen_kwargs["forced_bos_token_id"] = self.forced_bos
            with torch.inference_mode():
                gen = self.model.generate(**enc, **gen_kwargs)
            dec = self.tokenizer.batch_decode(gen, skip_special_tokens=True)
            for i, t in zip(idx, dec):
                out[i] = " ".join(t.split())
            done += len(idx)
            progress(done / max(len(texts), 1))
        return out

    def close(self):
        import gc
        self.model = None
        self.tokenizer = None
        gc.collect()
