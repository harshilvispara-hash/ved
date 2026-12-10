import os
import sys
import json
import time
import random
import asyncio
import tempfile
from datetime import datetime

import edge_tts
import pygame
import pyttsx3
import speech_recognition as sr
from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import get_news, get_weather
from alerts import start_watcher, alert_queue
from wake import wait_for_wake, transcribe, is_exit
from voicelock import verify, has_profile
import hashlib

sys.stdout.reconfigure(encoding="utf-8")
load_dotenv()

MODEL = "gemini-3.5-flash-lite"

# Use the microphone number that worked for you
MIC_INDEX = 2

# What Ved calls you
OWNER_NAME = "Harshil"

# True = Ved sleeps until you say "Hey Ved".
# False = Ved is always listening (the voice lock decides who may command him).
WAKE_WORD_ENABLED = True

# After an answer, Ved stays awake this many seconds, so you can keep talking
# without saying "Hey Ved" again.
AWAKE_SECONDS = 30

# True = small "hmm / okay" sounds and a spoken "Yes?" when he wakes up
FILLERS_ENABLED = True

# True = only your enrolled voice can give commands
VOICE_LOCK_ENABLED = True
if VOICE_LOCK_ENABLED and not has_profile():
    raise SystemExit(
        "Voice lock is on, but no voice is saved. Run: python voicelock.py enroll"
    )

# Set True once to test the alarm and voice, then set back to False
TEST_ALERT = False

RATES = {"en": "+30%", "hi": "+25%", "gu": "+25%"}

VOICES = {
    "en": "en-IN-PrabhatNeural",
    "hi": "hi-IN-MadhurNeural",
    "gu": "gu-IN-NiranjanNeural",
}

FILLER_TEXTS = ["Hmm.", "Okay.", "One sec.", "Let me check."]
ACK_TEXTS = ["Yes?", "I'm listening.", "Go ahead.", "हाँ, बोलिए।"]

MEMORY_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "memory.json"
)

recognizer = sr.Recognizer()
recognizer.pause_threshold = 0.6
client = genai.Client(http_options=types.HttpOptions(timeout=20000))
pygame.mixer.init()

should_exit = False


# ---- Ved's memory (saved on this laptop only) ----

def load_notes():
    try:
        with open(MEMORY_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_notes(notes):
    os.makedirs(os.path.dirname(MEMORY_PATH), exist_ok=True)
    with open(MEMORY_PATH, "w", encoding="utf-8") as f:
        json.dump(notes[-50:], f, ensure_ascii=False, indent=2)


# ---- Tools that Gemini can use by itself ----

def tool_time():
    """Get the current local time and date."""
    return datetime.now().strftime("%I:%M %p on %A, %d %B %Y")


def tool_news():
    """Get the latest news headlines (in English)."""
    return get_news()


def tool_weather():
    """Get the current weather for the user's city (in English)."""
    return get_weather()


def remember(fact: str):
    """Save a short fact about the user, or something they asked you to
    remember, such as a plan, a preference or an event. Never save passwords,
    OTPs, card numbers or other secrets."""
    notes = load_notes()
    notes.append(fact.strip())
    save_notes(notes)
    return "saved"


def forget_everything():
    """Delete all saved notes. Only when the user clearly asks you to forget
    everything."""
    save_notes([])
    return "deleted"


def goodbye():
    """Call this when the user says goodbye, bye, exit, or wants to stop,
    in English, Hindi or Gujarati."""
    global should_exit
    should_exit = True
    return "ok"


def build_system():
    notes = load_notes()
    notes_text = "\n".join("- " + n for n in notes) if notes else "(nothing saved yet)"
    return (
        f"You are Ved, {OWNER_NAME}'s personal voice assistant. You talk out "
        "loud like a warm, friendly, quick-witted friend, not like a manual. "
        "You receive the user's voice as audio. "
        "How to talk: use short natural sentences and contractions, and react "
        "like a person would (for example 'oh nice', 'hmm', 'got it', 'oh no'). "
        "Usually one to three sentences. Don't start every reply the same way. "
        f"Use {OWNER_NAME}'s name only now and then. Notice the tone of their "
        "voice: if they sound tired, stressed or excited, respond to that "
        "first, kindly. Add a little light humor sometimes, never forced. "
        "Now and then, not every time, end with one short, natural follow-up "
        "question. "
        "Language: always reply in the language the user spoke. English in "
        "English, Hindi in natural spoken Hindi using Devanagari script, "
        "Gujarati in natural spoken Gujarati using Gujarati script. "
        "Your answers are spoken aloud, so use plain text only: no markdown, "
        "lists, symbols or emojis. "
        "Honesty: you are an AI assistant. If someone sincerely asks, say so. "
        "Never claim to be human or to have a body, but you can be warm and "
        "friendly. "
        "Tools: use them for the time, date, news and weather. When the user "
        "tells you something worth keeping, or asks you to remember something, "
        "call remember with a short note. Never save passwords, OTPs, card "
        "numbers or other secrets. When they say goodbye, call the goodbye "
        "tool and say a short, friendly goodbye. "
        f"What you remember about {OWNER_NAME}:\n{notes_text}"
    )


def make_chat():
    return client.chats.create(
        model=MODEL,
        config=types.GenerateContentConfig(
            system_instruction=build_system(),
            tools=[tool_time, tool_news, tool_weather,
                   remember, forget_everything, goodbye],
        ),
    )


chat = make_chat()
turns = 0


# ---- Speaking ----

def detect_script(text):
    dev = sum("\u0900" <= c <= "\u097f" for c in text)
    guj = sum("\u0a80" <= c <= "\u0aff" for c in text)
    if guj > dev and guj > 0:
        return "gu"
    if dev > 0:
        return "hi"
    return "en"


def play_clip(path):
    try:
        pygame.mixer.music.load(path)
        pygame.mixer.music.play()
    except Exception:
        pass


def wait_audio():
    while pygame.mixer.music.get_busy():
        pygame.time.wait(50)
    try:
        pygame.mixer.music.unload()
    except Exception:
        pass


def speak(text):
    print("Ved:", text)
    lang = detect_script(text)
    spoken = text.replace("Ved", "Vayd") if lang == "en" else text
    try:
        path = os.path.join(tempfile.gettempdir(), "ved_speech.mp3")
        asyncio.run(
            edge_tts.Communicate(spoken, VOICES[lang], rate=RATES[lang]).save(path)
        )
        wait_audio()  # let any "hmm" finish first
        play_clip(path)
        wait_audio()
    except Exception as e:
        print("Voice error, using backup voice:", e)
        engine = pyttsx3.init()
        engine.say(spoken)
        engine.runAndWait()
        engine.stop()


CLIP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "clips")


async def _render_jobs(jobs):
    await asyncio.gather(
        *[edge_tts.Communicate(t, v, rate=r).save(p) for t, v, r, p in jobs],
        return_exceptions=True,
    )


def prepare_clips(texts):
    """Makes short voice clips once, then reuses them on every later start."""
    os.makedirs(CLIP_DIR, exist_ok=True)
    paths, jobs = [], []
    for text in texts:
        lang = detect_script(text)
        key = hashlib.md5(
            f"{VOICES[lang]}|{RATES[lang]}|{text}".encode("utf-8")
        ).hexdigest()[:12]
        path = os.path.join(CLIP_DIR, key + ".mp3")
        paths.append(path)
        if not (os.path.exists(path) and os.path.getsize(path) > 0):
            jobs.append((text, VOICES[lang], RATES[lang], path))
    if jobs:
        print(f"Making {len(jobs)} voice clips (only needed once)...")
        try:
            asyncio.run(_render_jobs(jobs))
        except Exception as e:
            print("Could not prepare voice clips:", e)
    return [p for p in paths if os.path.exists(p) and os.path.getsize(p) > 0]


def alarm():
    """Loud two-tone alarm (Windows). Skipped silently on other systems."""
    try:
        import winsound
        for _ in range(3):
            winsound.Beep(1000, 400)
            winsound.Beep(1500, 400)
    except Exception:
        pass


def chime():
    """Short double beep that means 'I'm listening'."""
    try:
        import winsound
        winsound.Beep(900, 120)
        winsound.Beep(1300, 160)
    except Exception:
        pass


def acknowledge():
    """Says a short 'Yes?' when woken up (or beeps if clips are unavailable)."""
    if ACKS:
        play_clip(random.choice(ACKS))
        wait_audio()
        time.sleep(0.15)
    else:
        chime()


def speak_alerts():
    while not alert_queue.empty():
        message = alert_queue.get()
        print("!!! ALERT:", message)
        alarm()
        speak(message)


def greeting():
    hour = datetime.now().hour
    if hour < 12:
        part = "Good morning"
    elif hour < 17:
        part = "Good afternoon"
    else:
        part = "Good evening"
    if WAKE_WORD_ENABLED:
        return f"{part}, {OWNER_NAME}. I'm here. Just say Hey Ved when you need me."
    return f"{part}, {OWNER_NAME}. I'm here."


# ---- Listening and thinking ----

def listen():
    with sr.Microphone(device_index=MIC_INDEX) as source:
        print("Listening...")
        try:
            audio = recognizer.listen(source, timeout=6, phrase_time_limit=12)
        except sr.WaitTimeoutError:
            return None
    return audio.get_wav_data(convert_rate=16000, convert_width=2)


def ask_ai(wav_bytes):
    global chat, turns
    if turns >= 8:
        chat = make_chat()  # fresh chat; saved notes are included again
        turns = 0
    try:
        response = chat.send_message([
            types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
            "The user just spoke this to you. Reply in the language they spoke.",
        ])
        turns += 1
        text = response.text
        if not text:
            return None
        return text.replace("*", "").replace("#", "").strip()
    except Exception as e:
        print("AI error:", e)
        return "Hmm, I can't reach my brain right now. Give me a moment."


def wants_exit(wav):
    """Quick offline check for a short 'bye' or 'goodbye'."""
    if len(wav) > 16000 * 2 * 3:  # only check clips shorter than ~3 seconds
        return False
    text = transcribe(wav)
    print("Short clip heard as:", repr(text))
    return is_exit(text)


# ---- Start up ----

print("Calibrating microphone, stay quiet for a second...")
with sr.Microphone(device_index=MIC_INDEX) as source:
    recognizer.adjust_for_ambient_noise(source, duration=1)

FILLERS, ACKS = [], []
if FILLERS_ENABLED:
    FILLERS = prepare_clips(FILLER_TEXTS)
    ACKS = prepare_clips(ACK_TEXTS)

start_watcher()  # checks for emergencies in the background
if TEST_ALERT:
    alert_queue.put("This is a test alert. Ved emergency alarm is working.")

speak(greeting())

awake_until = 0.0

while True:
    speak_alerts()
    awake = time.time() < awake_until

    # Sleeping: wait for the wake word (unless the wake word is turned off)
    if WAKE_WORD_ENABLED and not awake:
        print("Sleeping. Say 'Hey Ved'...")
        event = wait_for_wake(MIC_INDEX, alert_queue)
        speak_alerts()
        if event == "exit":
            speak("Goodbye!")
            break
        if event != "wake":
            continue
        acknowledge()

    wav = listen()
    if wav is None:
        continue  # heard nothing; keep waiting

    if wants_exit(wav):
        speak("Goodbye!")
        break

    t1 = time.time()
    if VOICE_LOCK_ENABLED:
        is_owner, dist = verify(wav)
        print("Voice check distance:", None if dist is None else round(dist, 2))
        if dist is None or not is_owner:
            if not awake and WAKE_WORD_ENABLED:
                if dist is None:
                    speak("Sorry, I didn't catch that clearly. Could you say it again?")
                else:
                    speak(f"Sorry, I only listen to {OWNER_NAME}.")
            continue  # while awake or always-on: silently ignore
    t2 = time.time()

    # Sometimes say "hmm" or "okay" while thinking, like a person would
    if FILLERS and random.random() < 0.6:
        play_clip(random.choice(FILLERS))

    answer = ask_ai(wav)
    t3 = time.time()

    if answer:
        speak(answer)
    t4 = time.time()
    print(
        f"[timing] voice check {t2 - t1:.1f}s | Gemini {t3 - t2:.1f}s | "
        f"speaking {t4 - t3:.1f}s"
    )

    if should_exit:
        break

    time.sleep(0.4)  # let the speaker echo fade before listening again
    awake_until = time.time() + AWAKE_SECONDS