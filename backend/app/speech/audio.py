"""Validation and decoding of recorded answers (untrusted uploads)."""

import io

import numpy as np

from app.speech.stt import SAMPLE_RATE

MIN_SECONDS = 1.0
SILENCE_RMS = 0.003  # ~ -50 dBFS: the loudest part of the recording is quieter than this → nothing was captured

# (magic check, extension, content type). Browsers record webm/opus (Chrome, Firefox, Edge), mp4/aac (Safari)
# or ogg/opus (older Firefox); WAV is accepted for tests and scripts.
_FORMATS = [
    (lambda b: b[:4] == b"\x1a\x45\xdf\xa3", "webm", "audio/webm"),
    (lambda b: b[:4] == b"OggS", "ogg", "audio/ogg"),
    (lambda b: b[4:8] == b"ftyp", "m4a", "audio/mp4"),
    (lambda b: b[:4] == b"RIFF" and b[8:12] == b"WAVE", "wav", "audio/wav"),
]


class AudioError(Exception):
    """The upload is not usable audio; the message is safe to show to the candidate."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def sniff(data: bytes) -> tuple[str, str]:
    """(extension, content type) from the file's magic bytes; the client's declared type is ignored."""
    for check, ext, ctype in _FORMATS:
        if len(data) >= 12 and check(data):
            return ext, ctype
    raise AudioError("Unsupported audio format. Please record again in a recent Chrome, Edge, Firefox or Safari.")


def decode(data: bytes, max_seconds: float) -> np.ndarray:
    """Decode to 16 kHz mono float32, stopping as soon as the audio runs longer than `max_seconds`
    (a small, very low-bitrate file can hold hours of audio; it must never be decoded in full)."""
    import av

    limit = int(max_seconds * SAMPLE_RATE)
    chunks: list[np.ndarray] = []
    total = 0
    try:
        with av.open(io.BytesIO(data), mode="r") as container:
            if not container.streams.audio:
                raise AudioError("The recording has no audio track.")
            stream = container.streams.audio[0]
            resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
            frames = container.decode(stream)
            while True:
                frame = next(frames, None)
                for out in resampler.resample(frame):
                    arr = out.to_ndarray().reshape(-1)
                    chunks.append(arr)
                    total += arr.size
                if total > limit:
                    raise AudioError(f"The recording is too long (limit {int(max_seconds)} seconds).")
                if frame is None:  # resampler flushed
                    break
    except AudioError:
        raise
    except Exception:  # noqa: BLE001 - corrupt / truncated / unsupported data
        raise AudioError("The recording could not be read. Please record your answer again.") from None
    if not chunks:
        raise AudioError("The recording is empty. Please record your answer again.")
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def check_content(audio: np.ndarray) -> None:
    if audio.size < MIN_SECONDS * SAMPLE_RATE:
        raise AudioError("The recording is too short. Please record your full answer.")
    frame = SAMPLE_RATE // 50  # 20 ms
    n = audio.size // frame
    rms = np.sqrt(np.mean(audio[: n * frame].reshape(n, frame) ** 2, axis=1))
    if float(np.percentile(rms, 95)) < SILENCE_RMS:
        raise AudioError("We couldn't hear anything. Check that the right microphone is selected and unmuted.")


def load_upload(data: bytes, max_bytes: int, max_seconds: float) -> tuple[np.ndarray, str, str]:
    """Validate an uploaded recording → (16 kHz mono samples, extension, content type)."""
    if not data:
        raise AudioError("The recording is empty. Please record your answer again.")
    if len(data) > max_bytes:
        raise AudioError(f"The recording is too large (max {max_bytes // (1024 * 1024)} MB).", 413)
    ext, ctype = sniff(data)
    audio = decode(data, max_seconds)
    check_content(audio)
    return audio, ext, ctype
