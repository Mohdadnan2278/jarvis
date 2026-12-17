import pyttsx3

def speak(text):
    engine = pyttsx3.init('sapi5')
    engine.setProperty('rate', 165)
    engine.setProperty('volume', 1.0)

    engine.say(text)
    engine.runAndWait()
    engine.stop()
    del engine

speak("Hello, I am JARVIS.")
speak("My voice system is working.")
speak("I can speak multiple sentences.")

print("Test completed.")