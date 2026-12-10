from datetime import datetime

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

print("Ved is online. Type 'bye' to stop.")

while True:
    text = input("You: ")
    answer = reply(text)
    if answer == "bye":
        print("Ved: Goodbye!")
        break
    print("Ved:", answer)