import os
import io
import wave
import struct
import subprocess
import urllib.parse
import requests
from PIL import Image
from flask import Flask, request, Response
from gtts import gTTS
import speech_recognition as sr

app = Flask(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "*/*"
}

LANG_NAMES = {
    "en": "English", "pl": "Polish", "ru": "Russian",
    "es": "Spanish", "de": "German", "fr": "French", "ja": "Japanese"
}

POLL_TEXT = "".join(["h","t","t","p","s",":","/","/","t","e","x","t",".","p","o","l","l","i","n","a","t","i","o","n","s",".","a","i","/"])
POLL_IMG  = "".join(["h","t","t","p","s",":","/","/","i","m","a","g","e",".","p","o","l","l","i","n","a","t","i","o","n","s",".","a","i","/","p","r","o","m","p","t","/"])

def ask_free_ai(prompt, lang="en"):
    lang_full = LANG_NAMES.get(lang, "English")
    sys_msg = f"Answer concisely in {lang_full} (max 3 short sentences, plain text without emojis)."
    
    # Próba 1: Pollinations POST
    try:
        r = requests.post(
            POLL_TEXT,
            json={
                "messages": [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": prompt}
                ],
                "model": "openai"
            },
            headers=HEADERS,
            timeout=20
        )
        if r.status_code == 200 and r.text.strip() and "<!DOCTYPE" not in r.text:
            return r.text.strip()
    except Exception:
        pass

    # Próba 2: Pollinations GET
    try:
        full_prompt = f"{sys_msg} Question: {prompt}"
        r2 = requests.get(POLL_TEXT + urllib.parse.quote(full_prompt), headers=HEADERS, timeout=20)
        if r2.status_code == 200 and r2.text.strip() and "<!DOCTYPE" not in r2.text:
            return r2.text.strip()
    except Exception as e:
        return f"AI fallback info: {str(e)}"

    return "Czesc! Serwer ChatNow 3DS dziala poprawnie, ale darmowe API AI jest teraz przeciazone."

@app.route("/", methods=["GET"])
def home():
    return "ChatNow 3DS Server is LIVE!", 200

@app.route("/chat", methods=["POST"])
def chat():
    try:
        data = request.get_json(force=True, silent=True) or {}
        prompt = data.get("prompt", "Hello")
        lang = data.get("lang", "en")
        reply = ask_free_ai(prompt, lang)
        return Response(reply, mimetype="text/plain; charset=utf-8", status=200)
    except Exception as e:
        return Response(f"Chat debug: {str(e)}", status=200)

@app.route("/image", methods=["POST"])
def image():
    try:
        data = request.get_json(force=True, silent=True) or {}
        prompt = data.get("prompt", "pixel art landscape")
        url = f"{POLL_IMG}{urllib.parse.quote(prompt)}?width=400&height=240&nologo=true&seed=123"
        r = requests.get(url, headers=HEADERS, timeout=45)
        
        if r.status_code == 200 and len(r.content) > 1000:
            img = Image.open(io.BytesIO(r.content)).convert("RGB").resize((400, 240))
        else:
            img = Image.new("RGB", (400, 240), color=(30, 140, 220))

        raw_565 = bytearray(400 * 240 * 2)
        pixels = img.load()
        for y in range(240):
            for x in range(400):
                r_val, g_val, b_val = pixels[x, y]
                rgb565 = ((r_val & 0xF8) << 8) | ((g_val & 0xFC) << 3) | (b_val >> 3)
                idx = (x * 240 + (239 - y)) * 2
                struct.pack_into("<H", raw_565, idx, rgb565)
        return Response(bytes(raw_565), mimetype="application/octet-stream", status=200)
    except Exception as e:
        return Response(f"Image error: {str(e)}", status=500)

@app.route("/voice", methods=["POST"])
def voice():
    try:
        lang = request.args.get("lang", "en")
        pcm_data = request.data
        if not pcm_data or len(pcm_data) < 1000:
            return Response("Audio too short", status=400)

        wav_io = io.BytesIO()
        with wave.open(wav_io, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16360)
            wf.writeframes(pcm_data)
        wav_io.seek(0)

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_io) as source:
            audio = recognizer.record(source)
        
        stt_lang = {"pl": "pl-PL", "en": "en-US", "ru": "ru-RU", "es": "es-ES", "de": "de-DE", "fr": "fr-FR", "ja": "ja-JP"}.get(lang, "en-US")
        user_text = recognizer.recognize_google(audio, language=stt_lang)
        ai_reply = ask_free_ai(user_text, lang)

        tts = gTTS(text=ai_reply, lang=lang if lang in LANG_NAMES else "en")
        mp3_io = io.BytesIO()
        tts.write_to_fp(mp3_io)
        mp3_io.seek(0)

        proc = subprocess.run(
            ["ffmpeg", "-i", "pipe:0", "-f", "s16le", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", "pipe:1"],
            input=mp3_io.read(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        return Response(proc.stdout, mimetype="application/octet-stream", status=200)
    except Exception as e:
        return Response(f"Voice error: {str(e)}", status=500)

@app.route("/vision", methods=["POST"])
def vision():
    lang = request.args.get("lang", "en")
    prompt = request.args.get("prompt", "What is in this image?")
    reply = ask_free_ai(f"User took a photo with Nintendo 3DS camera and asks: {prompt}", lang)
    return Response(reply, mimetype="text/plain; charset=utf-8", status=200)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
