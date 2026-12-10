import os
import sys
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

sys.stdout.reconfigure(encoding="utf-8")
load_dotenv()

MODEL = "gemini-3.5-flash-lite"

# Use the microphone number that worked for you
MIC_INDEX = 2

# Set True once to test the alarm and voice, then set back to False
TEST_ALERT = True

# Speech speed per language. "+0%" is normal. Higher is faster.
RATES = {"en": "+30%", "hi": "+25%", "gu": "+25%"}

VOICES = {
    "en": "en-IN-PrabhatNeural",
    "hi": "hi-IN-MadhurNeural",
    "gu": "gu-IN-NiranjanNeural",
}

recognizer = sr.Recognizer()
recognizer.pause_threshold = 0.6
client = genai.Client(http_options=types.HttpOptions(timeout=20000))
pygame.mixer.init()

should_exit = False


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


def goodbye():
    """Call this when the user says goodbye, bye, exit, or wants to stop,
    in English, Hindi or Gujarati."""
    global should_exit
    should_exit = True
    return "ok"


SYSTEM = (
    "You are Ved, a personal voice assistant. You receive the user's voice as "
    "audio. The user speaks English, Hindi or Gujarati. Always reply in the "
    "same language the user spoke: English in English, Hindi in Devanagari "
    "script, Gujarati in Gujarati script. Your answers are spoken aloud, so "
    "reply in one to three short sentences of plain text, with no markdown, "
    "lists or emojis. Use the tools for the time, date, news and weather. "
    "When you use news or weather in Hindi or Gujarati, translate it. When the "
    "user says goodbye, call the goodbye tool and say a short goodbye."
)


def make_chat():
    return client.chats.create(
        model=MODEL,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM,
            tools=[tool_time, tool_news, tool_weather, goodbye],
        ),
    )


chat = make_chat()
turns = 0


def detect_script(text):
    dev = sum("\u0900" <= c <= "\u097f" for c in text)
    guj = sum("\u0a80" <= c <= "\u0aff" for c in text)
    if guj > dev and guj > 0:
        return "gu"
    if dev > 0:
        return "hi"
    return "en"


def speak(text):
    print("Ved:", text)
    lang = detect_script(text)
    spoken = text.replace("Ved", "Vayd") if lang == "en" else text
    try:
        path = os.path.join(tempfile.gettempdir(), "ved_speech.mp3")
        asyncio.run(
            edge_tts.Communicate(spoken, VOICES[lang], rate=RATES[lang]).save(path)
        )
        pygame.mixer.music.load(path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.wait(100)
        pygame.mixer.music.unload()
    except Exception as e:
        print("Voice error, using backup voice:", e)
        engine = pyttsx3.init()
        engine.say(spoken)
        engine.runAndWait()
        engine.stop()


def alarm():
    """Loud two-tone alarm (Windows). Skipped silently on other systems."""
    try:
        import winsound
        for _ in range(3):
            winsound.Beep(1000, 400)
            winsound.Beep(1500, 400)
    except Exception:
        pass


def speak_alerts():
    while not alert_queue.empty():
        message = alert_queue.get()
        print("!!! ALERT:", message)
        alarm()
        speak(message)


def listen():
    with sr.Microphone(device_index=MIC_INDEX) as source:
        print("Listening...")
        try:
            audio = recognizer.listen(source, timeout=8, phrase_time_limit=12)
        except sr.WaitTimeoutError:
            print("Heard nothing (timeout)")
            return None
    return audio.get_wav_data(convert_rate=16000, convert_width=2)


def ask_ai(wav_bytes):
    global chat, turns
    if turns >= 8:
        chat = make_chat()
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
        return "Sorry, my AI brain is not reachable right now."


print("Calibrating microphone, stay quiet for a second...")
with sr.Microphone(device_index=MIC_INDEX) as source:
    recognizer.adjust_for_ambient_noise(source, duration=1)

start_watcher()  # starts checking for emergencies in the background
if TEST_ALERT:
    alert_queue.put("This is a test alert. Ved emergency alarm is working.")

speak("Ved is online. Say bye to stop.")

while True:
    speak_alerts()  # speaks any emergency alert first
    wav = listen()
    if wav is None:
        continue
    answer = ask_ai(wav)
    if answer:
        speak(answer)
    if should_exit:
        break