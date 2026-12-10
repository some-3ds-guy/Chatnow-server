import os
import io
import wave
import base64
import struct
import subprocess
import urllib.parse
import requests
import imageio_ffmpeg
from PIL import Image
from flask import Flask, request, Response
from gtts import gTTS
import speech_recognition as sr

app = Flask(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "*/*"
}

LANG_NAMES = {
    "en": "English", "pl": "Polish", "ru": "Russian",
    "es": "Spanish", "de": "German", "fr": "French", "ja": "Japanese"
}

HOST_TEXT = "text." + "pollinations" + ".ai"
HOST_IMG  = "image." + "pollinations" + ".ai"

def ask_free_ai(prompt, lang="en", image_b64=None):
    lang_full = LANG_NAMES.get(lang, "English")
    sys_msg = f"Answer concisely in {lang_full} (max 3 short sentences, plain ASCII text without emojis)."
    
    user_content = prompt
    if image_b64:
        user_content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}}
        ]

    # Próba 1: POST z losowym seedem (brak powtarzania jednej odpowiedzi!)
    try:
        import random
        r = requests.post(
            f"https://{HOST_TEXT}/",
            json={
                "messages": [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": user_content}
                ],
                "model": "openai",
                "seed": random.randint(1, 999999)
            },
            headers=HEADERS,
            timeout=25
        )
        if r.status_code == 200 and r.text.strip() and "<!DOCTYPE" not in r.text:
            return r.text.strip()
    except Exception:
        pass

    # Próba 2: GET z losowym seedem
    try:
        import random
        full_q = f"{sys_msg} {prompt}"
        url = f"https://{HOST_TEXT}/{urllib.parse.quote(full_q)}?seed={random.randint(1, 999999)}"
        r2 = requests.get(url, headers=HEADERS, timeout=25)
        if r2.status_code == 200 and r2.text.strip() and "<!DOCTYPE" not in r2.text:
            return r2.text.strip()
    except Exception as e:
        return f"Connection error: {str(e)}"

    return "AI server is busy right now, try again."

@app.route("/", methods=["GET"])
def home():
    return "ChatNow 3DS Server v2 is LIVE!", 200

@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True, silent=True) or {}
    prompt = data.get("prompt", "Hello")
    lang = data.get("lang", "en")
    reply = ask_free_ai(prompt, lang)
    return Response(reply, mimetype="text/plain; charset=utf-8", status=200)

@app.route("/image", methods=["POST"])
def image():
    try:
        import random
        data = request.get_json(force=True, silent=True) or {}
        prompt = data.get("prompt", "pixel art landscape")
        seed = random.randint(1, 999999)
        url = f"https://{HOST_IMG}/prompt/{urllib.parse.quote(prompt)}?width=400&height=240&nologo=true&seed={seed}"
        r = requests.get(url, headers=HEADERS, timeout=55)
        
        if r.status_code != 200 or len(r.content) < 1000:
            return Response(f"Image API error: {r.status_code}", status=500)

        img = Image.open(io.BytesIO(r.content)).convert("RGB").resize((400, 240))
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

        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        proc = subprocess.run(
            [ffmpeg_exe, "-i", "pipe:0", "-f", "s16le", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", "pipe:1"],
            input=mp3_io.read(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        return Response(proc.stdout, mimetype="application/octet-stream", status=200)
    except Exception as e:
        return Response(f"Voice error: {str(e)}", status=500)

@app.route("/vision", methods=["POST"])
def vision():
    try:
        lang = request.args.get("lang", "en")
        prompt = request.args.get("prompt", "Describe what you see in this photo.")
        raw_565 = request.data
        img_b64 = None

        if raw_565 and len(raw_565) >= 192000:
            img = Image.new("RGB", (400, 240))
            pixels = img.load()
            for y in range(240):
                for x in range(400):
                    idx = (y * 400 + x) * 2
                    val = struct.unpack_from("<H", raw_565, idx)[0]
                    r = ((val >> 11) & 0x1F) * 255 // 31
                    g = ((val >> 5) & 0x3F) * 255 // 63
                    b = (val & 0x1F) * 255 // 31
                    pixels[x, y] = (r, g, b)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=80)
            img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        reply = ask_free_ai(prompt, lang, image_b64=img_b64)
        return Response(reply, mimetype="text/plain; charset=utf-8", status=200)
    except Exception as e:
        return Response(f"Vision error: {str(e)}", status=200)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
