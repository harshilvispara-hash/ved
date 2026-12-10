import pyttsx3
import speech_recognition as sr
from datetime import datetime

# Set this to your microphone number if the default one doesn't work.
# Leave it as None to use the default microphone.
MIC_INDEX = 2

recognizer = sr.Recognizer()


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


def reply(command):
    command = command.lower().replace("?", "").replace(",", "")
    words = command.split()
    answers = []

    if "hello" in words or "hi" in words:
        answers.append("Hello, I am Ved.")
    if "time" in words:
        answers.append("It is " + datetime.now().strftime("%I:%M %p") + ".")
    if "date" in words:
        answers.append("Today is " + datetime.now().strftime("%d %B %Y") + ".")
    if "bye" in words or "exit" in words:
        return "bye"

    if answers:
        return " ".join(answers)
    return "I don't know that yet, but I'm learning."


speak("Ved is online. Say bye to stop.")

while True:
    text = listen()
    if not text:
        continue
    answer = reply(text)
    if answer == "bye":
        speak("Goodbye!")
        break
    speak(answer)