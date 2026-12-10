import json
import os
import sys

import numpy as np
import speech_recognition as sr
from vosk import KaldiRecognizer, SpkModel

from wake import model  # speech model already loaded for the wake word

BASE = os.path.dirname(os.path.abspath(__file__))
SPK_MODEL_PATH = os.path.join(BASE, "models", "vosk-model-spk-0.4")
PROFILE_PATH = os.path.join(BASE, "data", "voice_profile.json")

# Smaller distance = more similar voice. Lower = stricter.
# After enrolling, set this to the suggested value, then test with other people.
THRESHOLD = 0.35

# Used when you just press Enter at the microphone prompt
DEFAULT_MIC = 2

PHRASES = [
    "Hey Ved, what is the time today",
    "Hey Ved, tell me the latest news",
    "What is the weather",
    "Tell me a joke",
    "हे वेद, आज मौसम कैसा है",
    "हे वेद, मुझे आज की ताज़ा खबरें बताओ",
    "हे वेद, अभी कितने बजे हैं",
    "હે વેદ, આજે હવામાન કેવું છે",
    "હે વેદ, મને આજના તાજા સમાચાર કહો",
    "હે વેદ, હમણાં કેટલા વાગ્યા છે",
]

if not os.path.isdir(SPK_MODEL_PATH):
    raise SystemExit("Speaker model not found at: " + SPK_MODEL_PATH)

spk_model = SpkModel(SPK_MODEL_PATH)


def get_vector(wav_bytes):
    pcm = wav_bytes[44:]  # skip the 44-byte WAV header
    rec = KaldiRecognizer(model, 16000)
    rec.SetSpkModel(spk_model)
    rec.AcceptWaveform(pcm)
    result = json.loads(rec.FinalResult())
    if "spk" not in result:
        return None
    return np.array(result["spk"])


def cosine_dist(a, b):
    return 1 - np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))


def score(vec, profile):
    """Average distance to the 2 closest saved voiceprints."""
    dists = sorted(float(cosine_dist(vec, p)) for p in profile)
    k = min(2, len(dists))
    return float(np.mean(dists[:k]))


def load_profile():
    if not os.path.exists(PROFILE_PATH):
        return None
    with open(PROFILE_PATH) as f:
        data = json.load(f)
    arr = np.array(data["vectors"] if isinstance(data, dict) else data)
    if arr.ndim == 1:  # old single-fingerprint file
        arr = arr.reshape(1, -1)
    return arr


def has_profile():
    return os.path.exists(PROFILE_PATH)


def verify(wav_bytes):
    """Returns (is_owner, distance). Fails closed: no voice match = refused."""
    profile = load_profile()
    vec = get_vector(wav_bytes)
    if profile is None or vec is None:
        return False, None
    dist = score(vec, profile)
    return dist <= THRESHOLD, dist


def record_sample(mic_index, seconds=8):
    r = sr.Recognizer()
    with sr.Microphone(device_index=mic_index) as source:
        r.adjust_for_ambient_noise(source, duration=0.5)
        print("  Listening...")
        audio = r.listen(source, timeout=10, phrase_time_limit=seconds)
    return audio.get_wav_data(convert_rate=16000, convert_width=2)


def enroll(mic_index):
    print("Voice enrollment: 10 sentences in English, Hindi and Gujarati.")
    print("Use a quiet room and speak at your normal volume and distance.")
    vectors = []
    for phrase in PHRASES:
        print(f"\nSay: {phrase}")
        input("Press Enter, then speak...")
        vec = get_vector(record_sample(mic_index))
        if vec is None:
            print("  Too short or unclear, skipped.")
            continue
        vectors.append(vec)

    if len(vectors) < 6:
        print("\nNot enough good samples. Try again in a quieter room.")
        return

    # Estimate how far your own voice will measure from the saved prints
    own = []
    for i, v in enumerate(vectors):
        others = [x for j, x in enumerate(vectors) if j != i]
        own.append(round(score(v, others), 2))
    print("\nExpected distances for your own voice:", own)
    print("Highest:", max(own))
    print("Suggested THRESHOLD:", round(max(own) + 0.07, 2))

    os.makedirs(os.path.dirname(PROFILE_PATH), exist_ok=True)
    with open(PROFILE_PATH, "w") as f:
        json.dump({"vectors": [v.tolist() for v in vectors]}, f)
    print("Saved on this laptop only.")


def test(mic_index):
    print("Test mode. Say anything and see the distance. Ctrl + C to stop.")
    while True:
        input("\nPress Enter, then speak...")
        ok, dist = verify(record_sample(mic_index))
        if dist is None:
            print("  Could not measure that. Say a longer sentence.")
        else:
            print(f"  Distance: {dist:.2f}  ->  {'OWNER' if ok else 'NOT OWNER'}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2 or sys.argv[1] not in ("enroll", "test"):
        raise SystemExit("Use: python voicelock.py enroll   or   python voicelock.py test")
    answer = input(f"Microphone number (press Enter for {DEFAULT_MIC}): ").strip()
    mic = int(answer) if answer else DEFAULT_MIC
    if sys.argv[1] == "enroll":
        enroll(mic)
    else:
        test(mic)