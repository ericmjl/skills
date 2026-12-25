"""Offline inference in the pinned Spark container. All paths are job-local."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import soundfile as sf


def save(name, data):
    Path(name).write_text(json.dumps(data, ensure_ascii=False, indent=1))


def intervals(x, sr):
    from funasr_onnx.vad_bin import Fsmn_vad
    model = Fsmn_vad("runtime/vad", quantize=True, max_end_sil=350)
    model.vad_scorer_config["max_single_segment_time"] = 25000
    result = model(x)[0]
    slices = []
    for i, (left, right) in enumerate(result):
        lo, hi = int(left) * 16, min(len(x), int(right) * 16)
        y = x[lo:hi]
        n = len(y) // 160
        active = np.flatnonzero(np.mean(y[:n*160].reshape(n, 160)**2, axis=1) > .0035**2)
        a, b = lo / sr, hi / sr
        if len(active):
            a = lo / sr + int(active[0]) / 100
            b = lo / sr + (int(active[-1])+1) / 100
        if b > a:
            slices.append(dict(index=i, start=round(a, 4), end=round(b, 4),
                               vad_start=lo/sr, vad_end=hi/sr))
    return slices


def chunks(x, sr):
    # Split near a quiet point well before the 180 s forced-alignment limit.
    start = 0
    while start < len(x):
        end = len(x)
        if end-start > sr*155:
            center = start + sr*135
            end = min(range(center-6*sr, center+6*sr, sr//20),
                      key=lambda i: float(np.mean(x[i-1600:i+1600]**2)))
        yield start/sr, x[start:end]
        start = end


def transcribe(x, sr, prompt, destination="whisper.json"):
    import torch
    import whisper
    torch.set_num_threads(4)
    model = whisper.load_model("/models/large-v3.pt", device="cuda")
    rows = []
    for offset, block in chunks(x, sr):
        data = model.transcribe(block, language="zh", task="transcribe", temperature=0.,
                                beam_size=1, word_timestamps=True, fp16=True, verbose=None,
                                condition_on_previous_text=False, initial_prompt=prompt or None)
        for seg in data["segments"]:
            for item in [seg] + seg.get("words", []):
                for key in ("start", "end"):
                    item[key] = round(offset + item[key], 4)
            rows.append({key: seg[key] for key in ("start", "end", "text", "words")})
    save(destination, rows)


def transcribe_qwen(x, sr):
    import torch
    from qwen_asr import Qwen3ASRModel
    torch.set_num_threads(4)
    def snapshot(root):
        cache = Path(root)
        ref = cache / "refs/main"
        if ref.is_file():
            return str(cache/"snapshots"/ref.read_text().strip())
        return str(sorted((cache/"snapshots").iterdir())[-1])
    model = Qwen3ASRModel.from_pretrained(
        snapshot("/asr"), dtype=torch.bfloat16, device_map="cuda:0",
        attn_implementation="sdpa", max_inference_batch_size=1, max_new_tokens=2304,
        forced_aligner=snapshot("/align"),
        forced_aligner_kwargs={"dtype":torch.bfloat16, "device_map":"cuda:0"})
    words, texts = [], []
    for offset, block in chunks(x, sr):
        result = model.transcribe(audio=[(block,sr)], language=["Chinese"],
                                  return_time_stamps=True)[0]
        texts.append(result.text)
        for w in result.time_stamps or []:
            words.append(dict(text=w.text, start=round(offset+float(w.start_time),4),
                              end=round(offset+float(w.end_time),4)))
    save("qwen.json", dict(text=" ".join(texts), words=words))


if __name__ == "__main__":
    data, rate = sf.read("speech.wav", dtype="float32")
    if rate != 16000 or data.ndim != 1:
        raise ValueError("Expected mono 16 kHz audio")
    if sys.argv[1] == "vad":
        save("vad.json", intervals(data, rate))
    elif sys.argv[1] == "calibrate":
        from calibrate import apply
        vad = []
        for offset, block in chunks(data, rate):
            for v in intervals(block, rate):
                vad.append(dict(start=offset+v["start"], end=offset+v["end"]))
        grid = data[:len(data)//160*160].reshape(-1, 160)
        apply(vad, np.sqrt(np.mean(grid ** 2, axis=1)).tolist())
    elif sys.argv[1] == "verify":
        transcribe(data, rate, "", "after.json")
    elif sys.argv[1] == "whisper":
        transcribe(data, rate, Path("prompt.txt").read_text().strip())
    elif sys.argv[1] == "qwen":
        transcribe_qwen(data, rate)
    else:
        raise ValueError("Unsupported model")
