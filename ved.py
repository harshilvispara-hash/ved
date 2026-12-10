import os
import sys
import asyncio
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import edge_tts
import pygame
import pyttsx3
import speech_recognition as sr
from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import get_news, get_weather

sys.stdout.reconfigure(encoding="utf-8")
load_dotenv()

MODEL = "gemini-3.5-flash-lite"

# Use the microphone number that worked for you
MIC_INDEX = 2

# "auto" = detect English / Hindi / Gujarati by itself.
# If auto picks the wrong language, set one fixed mode: "en", "hi" or "gu".
LANG_MODE = "auto"

# Speech speed: "+0%" is normal, "+30%" is faster, "-10%" is slower
SPEECH_RATE = "+20%"

LANGS = {"en": "en-IN", "hi": "hi-IN", "gu": "gu-IN"}
NAMES = {"en": "English", "hi": "Hindi", "gu": "Gujarati"}
VOICES = {
    "en": "en-IN-PrabhatNeural",
    "hi": "hi-IN-MadhurNeural",
    "gu": "gu-IN-NiranjanNeural",
}
# Female voices: en-IN-NeerjaNeural, hi-IN-SwaraNeural, gu-IN-DhwaniNeural

TEXT = {
    "hello": {
        "en": "Hello, I am Ved.",
        "hi": "नमस्ते, मैं वेद हूँ।",
        "gu": "નમસ્તે, હું વેદ છું.",
    },
    "time": {
        "en": "It is {t}.",
        "hi": "अभी समय {t} है।",
        "gu": "અત્યારે સમય {t} છે.",
    },
    "date": {
        "en": "Today is {d}.",
        "hi": "आज की तारीख {d} है।",
        "gu": "આજની તારીખ {d} છે.",
    },
    "bye": {"en": "Goodbye!", "hi": "अलविदा!", "gu": "આવજો!"},
}

# (English words, text pieces that count as a match in Hindi/Gujarati)
INTENTS = {
    "hello": (("hello", "hi", "hey", "namaste"),
              ("नमस्ते", "हेलो", "हैलो", "નમસ્તે", "હેલો", "કેમ છો")),
    "time": (("time",),
             ("समय", "टाइम", "बजे", "સમય", "ટાઈમ", "વાગ્યા")),
    "date": (("date",),
             ("तारीख", "तारिख", "तिथि", "તારીખ")),
    "news": (("news", "headlines"),
             ("खबर", "ख़बर", "समाचार", "न्यूज", "સમાચાર", "ન્યૂઝ", "ન્યુઝ")),
    "weather": (("weather", "whether"),
                ("मौसम", "वेदर", "હવામાન", "વેધર")),
    "bye": (("bye", "exit"),
            ("अलविदा", "बाय", "આવજો", "બાય")),
}

recognizer = sr.Recognizer()
recognizer.pause_threshold = 0.6  # ends your sentence faster
client = genai.Client()  # reads GEMINI_API_KEY from .env
pygame.mixer.init()

chat = client.chats.create(
    model=MODEL,
    config=types.GenerateContentConfig(
        system_instruction=(
            "You are Ved, a personal voice assistant. Your answers are "
            "spoken aloud, so reply in one to three short sentences of "
            "plain text. No markdown, no lists, no emojis. Always reply in "
            "the same language the user used: English in English, Hindi in "
            "Devanagari script, Gujarati in Gujarati script."
        )
    ),
)


def detect_script(text):
    """Works out the language from the letters used."""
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
            edge_tts.Communicate(spoken, VOICES[lang], rate=SPEECH_RATE).save(path)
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


def try_language(audio, lang):
    try:
        result = recognizer.recognize_google(
            audio, language=LANGS[lang], show_all=True
        )
    except sr.RequestError as e:
        print("Internet/Google problem:", e)
        return lang, "", 0.0
    except Exception:
        return lang, "", 0.0
    if not result or "alternative" not in result:
        return lang, "", 0.0
    best = result["alternative"][0]
    return lang, best.get("transcript", ""), best.get("confidence", 0.0)


def listen():
    with sr.Microphone(device_index=MIC_INDEX) as source:
        print("Listening...")
        try:
            audio = recognizer.listen(source, timeout=8, phrase_time_limit=10)
        except sr.WaitTimeoutError:
            print("Heard nothing (timeout)")
            return ""

    codes = list(LANGS) if LANG_MODE == "auto" else [LANG_MODE]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda c: try_language(audio, c), codes))

    best_text, best_score = "", -1.0
    for lang, text, conf in results:
        if not text:
            continue
        score = conf + (0.05 if lang == "en" else 0.0)
        if score > best_score:
            best_text, best_score = text, score

    if not best_text:
        print("Heard sound, but couldn't understand it")
        return ""
    print("You:", best_text)
    return best_text


def ask_ai(text):
    try:
        response = chat.send_message(text)
        return response.text.replace("*", "").replace("#", "").strip()
    except Exception as e:
        print("AI error:", e)
        return "Sorry, my AI brain is not reachable right now."


def has(command, intent):
    words = set(command.split())
    english, pieces = INTENTS[intent]
    return any(w in words for w in english) or any(p in command for p in pieces)


def clean(text):
    return text.lower().replace("?", "").replace(",", "").replace(".", "")


def reply(command, lang):
    command = clean(command)
    answers = []

    if has(command, "hello"):
        answers.append(TEXT["hello"][lang])
    if has(command, "time"):
        t = datetime.now().strftime("%I:%M %p")
        answers.append(TEXT["time"][lang].format(t=t))
    if has(command, "date"):
        fmt = "%d %B %Y" if lang == "en" else "%d-%m-%Y"
        d = datetime.now().strftime(fmt)
        answers.append(TEXT["date"][lang].format(d=d))
    if has(command, "news"):
        data = get_news()
        if lang != "en":
            data = ask_ai(f"Say this to me in {NAMES[lang]}, short and natural: {data}")
        answers.append(data)
    if has(command, "weather"):
        data = get_weather()
        if lang != "en":
            data = ask_ai(f"Say this to me in {NAMES[lang]}, short and natural: {data}")
        answers.append(data)

    if answers:
        return " ".join(answers)
    return None  # not a built-in command, so the AI will handle it


# Calibrate the microphone once, so every turn is faster
print("Calibrating microphone, stay quiet for a second...")
with sr.Microphone(device_index=MIC_INDEX) as source:
    recognizer.adjust_for_ambient_noise(source, duration=1)

speak("Ved is online. Say bye to stop.")

while True:
    text = listen()
    if not text:
        continue
    lang = detect_script(text)
    if has(clean(text), "bye"):
        speak(TEXT["bye"][lang])
        break
    answer = reply(text, lang)
    if answer is None:
        answer = ask_ai(text)
    speak(answer)