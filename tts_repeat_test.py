import subprocess
import base64

def speak(text):
    encoded = base64.b64encode(
        text.encode("utf-16le")
    ).decode("ascii")

    command = f"""
    Add-Type -AssemblyName System.Speech
    $voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $text = [System.Text.Encoding]::Unicode.GetString(
        [System.Convert]::FromBase64String('{encoded}')
    )
    $voice.Speak($text)
    $voice.Dispose()
    """

    subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        check=True
    )

speak("First speech command.")
speak("Second speech command.")
speak("Third speech command.")

print("Test complete.")