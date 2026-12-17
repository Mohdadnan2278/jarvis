import pyttsx3

print("Starting JARVIS audio test...")

engine = pyttsx3.init('sapi5')

voices = engine.getProperty('voices')

print("Available voices:", len(voices))

engine.setProperty('rate', 165)
engine.setProperty('volume', 1.0)

engine.setProperty('voice', voices[0].id)

print("Speaking now...")

engine.say("Hello. This is JARVIS testing the main project audio.")

engine.runAndWait()

print("Audio test finished.")