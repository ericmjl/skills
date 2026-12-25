# Backends

Start on the local machine. On Apple Silicon, use native speech executables
with local weights. The skill supplies the audio conversion and file formats.
You supply the executables or wrap installed tools to match these interfaces.
Run commands from a trusted shell. Never read credentials from project files.

## Speech recognition

```bash
export VIDEO_EDIT_ASR_BACKEND="$HOME/bin/transcribe-video"
# Optional independent pass
export VIDEO_EDIT_ASR_SECOND_BACKEND="$HOME/bin/align-video"
```

Each value names one executable, with no inline options. Use an absolute path
or a command on PATH. The two arguments are the language (`auto`, `en` or
`zh`) and a glossary hint, possibly empty. Read raw mono 16 kHz signed
little-endian 16-bit PCM from stdin. Send diagnostics to stderr and print one
UTF-8 JSON array to stdout. Return a nonzero status on failure.

```json
[{"start":0.1,"end":1.3,"text":"Try again.","words":[
  {"start":0.1,"end":0.5,"word":"Try"},
  {"start":0.6,"end":1.3,"word":"again."}
]}]
```

Use seconds from the beginning of this input, in order. Preserve punctuation,
restart cues, quiet words and mixed-language terms. Return an empty array
only for confirmed absence of speech. A wrapper that needs a WAV can convert
stdin with `ffmpeg -f s16le -ar 16000 -ac 1 -i pipe:0 speech.wav` in a
private temporary directory. Convert the recognizer's word times to seconds
and remove that directory on exit. For long audio, split near quiet points
and add each chunk's start time back to every timestamp.

Without the second executable, both transcript files use the first result.
Describe this as one pass. The primary executable also receives the actual
rendered audio with an empty hint for the word check.

## Optional text suggestions

Leave `VIDEO_EDIT_LLM_PROVIDER` unset for deterministic proposals and
agent-written decisions and translations. To enable suggestions, set that
variable, `VIDEO_EDIT_LLM_MODEL` and `VIDEO_EDIT_LLM_BASE_URL` in the
environment. Use the server's model identifier. The URL is the API prefix
without the route in the table. Only send transcripts and live edit logs to approved endpoints.

| Provider value | Route appended | Environment credential |
| --- | --- | --- |
| `openai-compatible` | `/chat/completions` | `OPENAI_API_KEY` for authenticated endpoints |
| `anthropic` | `/messages` | `ANTHROPIC_API_KEY` |
| `ollama` | `/api/chat` | optional `OLLAMA_API_KEY` |

Use HTTPS or loopback HTTP. Include `/v1` in the prefix where required.
For a local Ollama server the prefix is typically `http://localhost:11434`.
The adapter requests JSON, checks ranges, IDs and text, then retries malformed
output once. If the service is unavailable or retry fails, finish the work
from the transcripts. Remove the provider setting if configuration is incomplete.
Keep keys out of URLs, arguments, logs and JSON files.

## Voice and remote execution

For [dubbing](dubbing.md), set `VIDEO_EDIT_TTS_BACKEND` to a single executable.
It reads one JSON object on stdin and writes only a mono 24 kHz 16-bit PCM WAV
to stdout. The backend manages voice enrollment and must reject an unknown
profile or revision. Use an authorized reference and verbatim transcript when
enrolling a cloned voice. Keep the reference, checksum and saved features in
the backend's private library. Never substitute a new sample or use generated
speech as the reference.

```json
{"profile":{"id":"speaker-a","revision":"1"},"spoken":"Look at the left axis.","language":"en","seed":212}
```

Set `VIDEO_EDIT_GPU_HOST` only for a trusted SSH alias with the speech
executables installed, for example on a remote NVIDIA GPU. That sends audio,
hints and synthesis requests through SSH stdin or arguments. Use executable
paths on that host. Test passwordless access first. The host needs its own
authorized voice library. Unset the variable to return to local execution.
FFmpeg and editing stay local. The skill stages no remote files. Require
wrappers to clean up their own temporary files on errors and disconnects.
After interruption, verify cleanup on the host before reporting success.
Never clear shared caches, stop other jobs or remove unrelated files.
