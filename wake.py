import audioop
import json
import os

import pyaudio
from vosk import KaldiRecognizer, Model, SetLogLevel

MODEL_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "models",
    "vosk-model-small-en-us-0.15",
)

# Vosk may hear "Ved" as another word, so list the ways it can come out.
WAKE_WORDS = [
    "hey ved", "hey wade", "hey veda", "hey vade", "a ved",
    "a weird", "hey weird", "he did", "hey there",
]

EXIT_ENABLED = True  # set False if people saying "bye" nearby shuts Ved down
DEBUG = True  # prints what Vosk hears, to help tune WAKE_WORDS

SetLogLevel(-1)

if not os.path.isdir(MODEL_PATH):
    raise SystemExit(
        "Vosk model not found. Expected it at:\n" + MODEL_PATH +
        "\nDownload vosk-model-small-en-us-0.15 and unzip it into the models folder."
    )

model = Model(MODEL_PATH)


def is_wake(text):
    # Only wake when the whole spoken phrase matches, not a longer sentence
    return text.strip() in WAKE_WORDS


EXIT_PHRASES = {
    "bye", "by", "buy", "bye bye", "by by", "buy buy", "goodbye", "good bye",
    "goodby", "good by", "bye ved", "ved bye", "hey ved bye", "bye bye ved",
    "good night", "shut down", "shutdown", "exit",
}


def is_exit(text):
    if not EXIT_ENABLED:
        return False
    # Whole phrase must match, so "buy milk" will not shut Ved down
    return text.strip() in EXIT_PHRASES


def transcribe(wav_bytes):
    """Quick offline transcription of a short recording."""
    rec = KaldiRecognizer(model, 16000)
    rec.AcceptWaveform(wav_bytes[44:])  # skip the 44-byte WAV header
    return json.loads(rec.FinalResult()).get("text", "")


def _open_stream(pa, mic_index):
    try:
        stream = pa.open(
            format=pyaudio.paInt16, channels=1, rate=16000, input=True,
            input_device_index=mic_index, frames_per_buffer=4000,
        )
        return stream, 16000
    except Exception:
        rate = int(pa.get_device_info_by_index(mic_index)["defaultSampleRate"])
        stream = pa.open(
            format=pyaudio.paInt16, channels=1, rate=rate, input=True,
            input_device_index=mic_index, frames_per_buffer=4000,
        )
        return stream, rate


def wait_for_wake(mic_index, alert_queue):
    """Blocks until something happens. Returns:
    "wake"  = the wake word was heard
    "exit"  = a goodbye was heard
    "alert" = an emergency alert is waiting"""
    rec = KaldiRecognizer(model, 16000)
    pa = pyaudio.PyAudio()
    stream, rate = _open_stream(pa, mic_index)
    state = None
    try:
        while True:
            if not alert_queue.empty():
                return "alert"
            data = stream.read(4000, exception_on_overflow=False)
            if rate != 16000:
                data, state = audioop.ratecv(data, 2, 1, rate, 16000, state)
            if rec.AcceptWaveform(data):
                text = json.loads(rec.Result()).get("text", "")
                if not text:
                    continue
                if DEBUG:
                    print("Heard:", text)
                if is_exit(text):
                    return "exit"
                if is_wake(text):
                    return "wake"
    finally:
        stream.stop_stream()
        stream.close()
        pa.terminate()


if __name__ == "__main__":
    import queue

    mic = int(input("Microphone number (your MIC_INDEX): "))
    print("Say 'Hey Ved'. Press Ctrl + C to stop.")
    q = queue.Queue()
    while True:
        event = wait_for_wake(mic, q)
        print(f">>> EVENT: {event} <<<")