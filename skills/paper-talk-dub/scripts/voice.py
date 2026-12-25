"""Offline container entry point for in-context cloning and independent English ASR."""
import json
from pathlib import Path
import sys
import wave

import numpy as np
import torch


def voice_prompt(model, ref, device="cuda:0"):
    from qwen_tts.inference.qwen3_tts_model import VoiceClonePromptItem
    from safetensors import safe_open
    from safetensors.torch import save_file

    identity = ref.get("identity")
    if not ref.get("cached"):
        torch.manual_seed(212)
        items = model.create_voice_clone_prompt(
            ref_audio="ref.wav", ref_text=ref["text"], x_vector_only_mode=False)
        if not identity:
            return items
        item, = items
        if item.x_vector_only_mode or not item.icl_mode or item.ref_text != ref["text"]:
            raise ValueError("Unexpected A prompt mode")
        tensors = {"ref_code": item.ref_code.detach().cpu().contiguous(),
                   "ref_spk_embedding": item.ref_spk_embedding.detach().cpu().contiguous()}
        save_file(tensors, "voice.safetensors", metadata=identity)
    # Use the reloaded representation even on first use, before promoting it to the local library.
    with safe_open("voice.safetensors", framework="pt", device="cpu") as saved:
        if not identity or saved.metadata() != identity:
            raise ValueError("A prompt identity mismatch")
        code = saved.get_tensor("ref_code")
        embedding = saved.get_tensor("ref_spk_embedding")
        if not ref.get("cached") and not (torch.equal(code, tensors["ref_code"]) and
                                          torch.equal(embedding, tensors["ref_spk_embedding"])):
            raise ValueError("Saved prompt differs from the original")
        if not code.numel() or not embedding.numel() or not torch.isfinite(embedding).all():
            raise ValueError("Invalid A prompt tensors")
        return [VoiceClonePromptItem(ref_code=code.to(device), ref_spk_embedding=embedding.to(device),
                                     ref_text=ref["text"], x_vector_only_mode=False, icl_mode=True)]


def batches(units):
    # A different seed or an explicit retry must not inherit another take's RNG.
    grouped = {}
    for unit in units:
        if unit["id"] == "u0001" or unit.get("attempt", 0):
            yield [unit]
        else:
            grouped.setdefault(unit["seed"], []).append(unit)
    for group in grouped.values():
        group.sort(key=lambda u: len(u["spoken"]))
        for i in range(0, len(group), 4):
            yield group[i:i+4]


def generate(model, prompt, group, meta):
    import soundfile as sf

    seed = group[0]["seed"]
    names = [u["id"] for u in group]
    torch.manual_seed(seed)
    try:
        audio, rate = model.generate_voice_clone(
            text=[u["spoken"] for u in group], language=["English"]*len(group),
            voice_clone_prompt=prompt, temperature=0.82, subtalker_temperature=0.85,
            top_p=0.95, max_new_tokens=450)
        if len(audio) != len(group):
            raise ValueError("Unexpected TTS output count")
    except Exception as exc:
        if len(group) == 1:
            meta[names[0]] = dict(seed=seed, batch=names, error="TTS: " + type(exc).__name__)
            return
        print("Batch fallback", names, type(exc).__name__, flush=True)
    else:
        for u, raw in zip(group, audio, strict=True):
            name = u["id"]
            row = meta[name] = dict(seed=seed, batch=names, attempt=u.get("attempt", 0))
            try:
                samples = np.asarray(raw, dtype=np.float32).reshape(-1)
                count = len(u["spoken"].split())
                if (rate != 24000 or not max(0.5, count/5.6) < samples.size/rate < min(34, count/1.32+3.5)
                        or not np.isfinite(samples).all()):
                    raise ValueError("Invalid duration, samples or sample rate")
                peak = float(np.max(np.abs(samples)))
                if peak <= 0.001:
                    raise ValueError("Silent generation")
                if peak > 0.98:
                    samples = samples * (0.98 / peak)
                sf.write(name + ".wav", samples, rate, subtype="PCM_16")
            except (ValueError, TypeError, RuntimeError, OSError) as exc:
                row["error"] = "TTS: " + str(exc)[:160]
        return
    torch.cuda.empty_cache()
    for unit in group:
        generate(model, prompt, [unit], meta)


def clone(plan):
    from qwen_tts import Qwen3TTSModel

    model = Qwen3TTSModel.from_pretrained("/work/base", device_map="cuda:0",
                                          dtype=torch.bfloat16, attn_implementation="sdpa")
    meta = {}
    with torch.inference_mode():
        prompt = voice_prompt(model, plan["ref"])
        for group in batches(plan["units"]):
            generate(model, prompt, group, meta)
    Path("batch.json").write_text(json.dumps(meta))


def recognize(plan):
    import whisper

    model = whisper.load_model("/voice-qa.pt", device="cuda")
    meta = json.loads(Path("batch.json").read_text())
    for name, row in meta.items():
        if "error" in row:
            continue
        try:
            with wave.open(name + ".16.wav", "rb") as src:
                audio = np.frombuffer(src.readframes(src.getnframes()), dtype="<i2").astype(np.float32)
            result = model.transcribe(audio / 32768.0, language="en", task="transcribe", word_timestamps=True,
                                      temperature=0.0, condition_on_previous_text=False, fp16=True)
            words = [w for s in result["segments"] for w in s.get("words", [])]
            with wave.open(name + ".wav", "rb") as take:
                samples = take.getnframes()
            data = dict(transcript=result["text"], words=words, samples=samples, rate=24000, generation=row)
            Path(name + ".json").write_text(json.dumps(data, default=float, ensure_ascii=False))
        except Exception as exc:
            row["error"] = "Whisper: " + type(exc).__name__
    Path("batch.json").write_text(json.dumps(meta))


if __name__ == "__main__":
    torch.set_num_threads(4)
    {"tts": clone, "qa": recognize}[sys.argv[1]](json.loads(Path("request.json").read_text()))
