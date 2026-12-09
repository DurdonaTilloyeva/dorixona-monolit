import os
from datetime import date, timedelta

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)
MONOLIT_URL = os.environ.get("MONOLIT_URL", "http://localhost:5000")
STANDART_KUN = int(os.environ.get("STANDART_KUN", "30"))


@app.get("/health")
def health():
    return jsonify(holat="ok")


@app.get("/api/ogohlantirish")
def ogohlantirish():
    try:
        kun = int(request.args.get("kun", STANDART_KUN))
    except ValueError:
        return jsonify(xato="‘kun’ butun son bo‘lishi kerak"), 400
    if kun < 0:
        return jsonify(xato="‘kun’ manfiy bo‘lmasligi kerak"), 400

    try:
        javob = requests.get(f"{MONOLIT_URL}/api/dorilar", timeout=5)
        javob.raise_for_status()
        dorilar = javob.json()
    except requests.RequestException:
        return jsonify(xato="monolit servisi javob bermadi"), 503

    bugun = date.today()
    chegara = bugun + timedelta(days=kun)
    muddati_otgan, yaqinlashgan = [], []
    for d in dorilar:
        muddat = date.fromisoformat(d["yaroqlilik_muddati"])
        if muddat < bugun:
            muddati_otgan.append(d)
        elif muddat <= chegara:
            yaqinlashgan.append(d)

    return jsonify(kun=kun, muddati_otgan=muddati_otgan, yaqinlashgan=yaqinlashgan)


if __name__ == "__main__":
    app.run(debug=True, port=5001)
