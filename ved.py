import os
import pyttsx3
import speech_recognition as sr
from datetime import datetime
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

# Change this if Google gives you a newer model name (see notes below)
MODEL = "gemini-3-flash-preview"

# Use the microphone number that worked for you
MIC_INDEX = 2

recognizer = sr.Recognizer()
client = genai.Client()  # reads GEMINI_API_KEY from .env

chat = client.chats.create(
    model=MODEL,
    config=types.GenerateContentConfig(
        system_instruction=(
            "You are Ved, a personal voice assistant. Your answers are "
            "spoken aloud, so reply in one to three short sentences of "
            "plain text. No markdown, no lists, no emojis."
        )
    ),
)


def speak(text):
    print("Ved:", text)
    spoken = text.replace("Ved", "Vayd")
    engine = pyttsx3.init()
    engine.say(spoken)
    engine.runAndWait()
    engine.stop()


def listen():
    with sr.Microphone(device_index=MIC_INDEX) as source:
        print("Listening...")
        recognizer.adjust_for_ambient_noise(source, duration=1)
        try:
            audio = recognizer.listen(source, timeout=8, phrase_time_limit=10)
        except sr.WaitTimeoutError:
            print("Heard nothing (timeout)")
            return ""
    try:
        text = recognizer.recognize_google(audio, language="en-IN")
        print("You:", text)
        return text
    except sr.UnknownValueError:
        print("Heard sound, but couldn't understand it")
        return ""
    except sr.RequestError as e:
        print("Internet/Google problem:", e)
        return ""


def ask_ai(text):
    try:
        response = chat.send_message(text)
        return response.text.replace("*", "").replace("#", "").strip()
    except Exception as e:
        print("AI error:", e)
        return "Sorry, my AI brain is not reachable right now."


def reply(command):
    command = command.lower().replace("?", "").replace(",", "")
    words = command.split()
    answers = []

    if "bye" in words or "exit" in words:
        return "bye"
    if "hello" in words or "hi" in words:
        answers.append("Hello, I am Ved.")
    if "time" in words:
        answers.append("It is " + datetime.now().strftime("%I:%M %p") + ".")
    if "date" in words:
        answers.append("Today is " + datetime.now().strftime("%d %B %Y") + ".")

    if answers:
        return " ".join(answers)
    return None  # not a built-in command, so the AI will handle it


speak("Ved is online. Say bye to stop.")

while True:
    text = listen()
    if not text:
        continue
    answer = reply(text)
    if answer == "bye":
        speak("Goodbye!")
        break
    if answer is None:
        answer = ask_ai(text)
    speak(answer)