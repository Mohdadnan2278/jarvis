import pyttsx3
import time

engine = pyttsx3.init("sapi5")

engine.setProperty("rate", 140)
engine.setProperty("volume", 1.0)

tests = [
    "This is sentence number one.",
    "This is sentence number two.",
    "This is sentence number three.",
    "This is sentence number four.",
    "This is sentence number five."
]

for sentence in tests:
    print("Speaking:", sentence)
    engine.say(sentence)
    engine.runAndWait()
    time.sleep(1)

print("ALL TESTS COMPLETED")
engine.stop()