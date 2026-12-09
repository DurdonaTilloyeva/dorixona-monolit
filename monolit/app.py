import os
from datetime import date, datetime, timedelta

import requests
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "lokal-test-kaliti")
uri = os.environ.get("DATABASE_URL", "sqlite:///dorixona.db")
# Render PostgreSQL manzili "postgres://" bilan boshlanadi, SQLAlchemy "postgresql://" talab qiladi
app.config["SQLALCHEMY_DATABASE_URI"] = uri.replace("postgres://", "postgresql://", 1)
ALERT_SERVICE_URL = os.environ.get("ALERT_SERVICE_URL", "http://localhost:5001")

db = SQLAlchemy(app)


class Kategoriya(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nomi = db.Column(db.String(100), unique=True, nullable=False)
    dorilar = db.relationship("Dori", backref="kategoriya", lazy=True)


class Dori(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nomi = db.Column(db.String(150), nullable=False)
    ishlab_chiqaruvchi = db.Column(db.String(150))
    narx = db.Column(db.Numeric(12, 2), nullable=False)
    qoldiq = db.Column(db.Integer, nullable=False, default=0)
    yaroqlilik_muddati = db.Column(db.Date, nullable=False)
    kategoriya_id = db.Column(db.Integer, db.ForeignKey("kategoriya.id"), nullable=False)
    sotuvlar = db.relationship("Sotuv", backref="dori", lazy=True, cascade="all, delete-orphan")


class Sotuv(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    dori_id = db.Column(db.Integer, db.ForeignKey("dori.id"), nullable=False)
    miqdor = db.Column(db.Integer, nullable=False)
    jami = db.Column(db.Numeric(12, 2), nullable=False)
    sana = db.Column(db.DateTime, default=datetime.utcnow)


with app.app_context():
    db.create_all()
    if Kategoriya.query.count() == 0:
        for nomi in ["Og‘riq qoldiruvchi", "Vitamin", "Shamollashga qarshi"]:
            db.session.add(Kategoriya(nomi=nomi))
        db.session.commit()


def ogohlantirish_hisobla(kun):
    """Asl (modernizatsiyagacha) hisoblash mantig‘i — monolit ichida."""
    bugun = date.today()
    chegara = bugun + timedelta(days=kun)
    otgan, yaqin = [], []
    for d in Dori.query.all():
        if d.yaroqlilik_muddati < bugun:
            otgan.append(d)
        elif d.yaroqlilik_muddati <= chegara:
            yaqin.append(d)
    return otgan, yaqin


def forma_qiymatlari(form):
    nomi = form.get("nomi", "").strip()
    narx = float(form["narx"])
    qoldiq = int(form["qoldiq"])
    muddat = date.fromisoformat(form["yaroqlilik_muddati"])
    kategoriya_id = int(form["kategoriya_id"])
    if not nomi or narx <= 0 or qoldiq < 0:
        raise ValueError("Noto‘g‘ri qiymat")
    return dict(
        nomi=nomi,
        ishlab_chiqaruvchi=form.get("ishlab_chiqaruvchi", "").strip(),
        narx=narx,
        qoldiq=qoldiq,
        yaroqlilik_muddati=muddat,
        kategoriya_id=kategoriya_id,
    )


@app.route("/")
def index():
    return render_template(
        "index.html",
        dori_soni=Dori.query.count(),
        kategoriya_soni=Kategoriya.query.count(),
        kam_qolgan=Dori.query.filter(Dori.qoldiq < 10).all(),
        jami_tushum=db.session.query(db.func.coalesce(db.func.sum(Sotuv.jami), 0)).scalar(),
    )


@app.route("/dorilar")
def dorilar():
    q = request.args.get("q", "").strip()
    query = Dori.query
    if q:
        query = query.filter(Dori.nomi.ilike(f"%{q}%"))
    return render_template("dorilar.html", dorilar=query.order_by(Dori.nomi).all(), q=q)


@app.route("/dorilar/qosh", methods=["GET", "POST"])
def dori_qosh():
    kategoriyalar = Kategoriya.query.order_by(Kategoriya.nomi).all()
    if request.method == "POST":
        try:
            qiymat = forma_qiymatlari(request.form)
        except (KeyError, ValueError):
            flash("Ma’lumotlar noto‘g‘ri kiritilgan", "danger")
            return render_template("dori_forma.html", dori=None, kategoriyalar=kategoriyalar), 400
        db.session.add(Dori(**qiymat))
        db.session.commit()
        flash("Dori qo‘shildi", "success")
        return redirect(url_for("dorilar"))
    return render_template("dori_forma.html", dori=None, kategoriyalar=kategoriyalar)


@app.route("/dorilar/<int:dori_id>/tahrirlash", methods=["GET", "POST"])
def dori_tahrirlash(dori_id):
    d = db.get_or_404(Dori, dori_id)
    kategoriyalar = Kategoriya.query.order_by(Kategoriya.nomi).all()
    if request.method == "POST":
        try:
            qiymat = forma_qiymatlari(request.form)
        except (KeyError, ValueError):
            flash("Ma’lumotlar noto‘g‘ri kiritilgan", "danger")
            return render_template("dori_forma.html", dori=d, kategoriyalar=kategoriyalar), 400
        for maydon, yangi in qiymat.items():
            setattr(d, maydon, yangi)
        db.session.commit()
        flash("Ma’lumot yangilandi", "success")
        return redirect(url_for("dorilar"))
    return render_template("dori_forma.html", dori=d, kategoriyalar=kategoriyalar)


@app.route("/dorilar/<int:dori_id>/ochirish", methods=["POST"])
def dori_ochirish(dori_id):
    d = db.get_or_404(Dori, dori_id)
    db.session.delete(d)
    db.session.commit()
    flash("Dori o‘chirildi", "success")
    return redirect(url_for("dorilar"))


@app.route("/sotuv/<int:dori_id>", methods=["POST"])
def sotuv(dori_id):
    d = db.get_or_404(Dori, dori_id)
    try:
        miqdor = int(request.form["miqdor"])
    except (KeyError, ValueError):
        miqdor = 0
    if miqdor <= 0 or miqdor > d.qoldiq:
        flash("Miqdor noto‘g‘ri yoki qoldiqdan ko‘p", "danger")
        return redirect(url_for("dorilar"))
    if d.yaroqlilik_muddati < date.today():
        flash("Muddati o‘tgan dorini sotish mumkin emas", "danger")
        return redirect(url_for("dorilar"))
    d.qoldiq -= miqdor
    db.session.add(Sotuv(dori_id=d.id, miqdor=miqdor, jami=d.narx * miqdor))
    db.session.commit()
    flash("Sotuv saqlandi", "success")
    return redirect(url_for("dorilar"))


@app.route("/api/dorilar")
def api_dorilar():
    return jsonify([
        {
            "id": d.id,
            "nomi": d.nomi,
            "narx": float(d.narx),
            "qoldiq": d.qoldiq,
            "yaroqlilik_muddati": d.yaroqlilik_muddati.isoformat(),
        }
        for d in Dori.query.order_by(Dori.nomi).all()
    ])


@app.route("/ichki-ogohlantirish")
def ichki_ogohlantirish():
    """Asl variant: hisob monolit ichida bajariladi (solishtirish uchun)."""
    kun = request.args.get("kun", 30, type=int)
    otgan, yaqin = ogohlantirish_hisobla(kun)
    fmt = lambda d: {"nomi": d.nomi, "yaroqlilik_muddati": d.yaroqlilik_muddati.isoformat()}
    return jsonify(kun=kun, muddati_otgan=[fmt(d) for d in otgan], yaqinlashgan=[fmt(d) for d in yaqin])


@app.route("/ogohlantirish")
def ogohlantirish():
    """Modernizatsiyalangan variant: hisob alohida mikroservisda bajariladi."""
    kun = request.args.get("kun", 30, type=int)
    try:
        javob = requests.get(
            f"{ALERT_SERVICE_URL}/api/ogohlantirish", params={"kun": kun}, timeout=5
        )
        javob.raise_for_status()
        natija = javob.json()
    except requests.RequestException:
        flash("Ogohlantirish xizmati javob bermadi", "danger")
        natija = {"muddati_otgan": [], "yaqinlashgan": []}
    return render_template("ogohlantirish.html", natija=natija, kun=kun)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
