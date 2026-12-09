import os
os.environ["DATABASE_URL"] = "sqlite://"  # testlar uchun xotiradagi baza

from datetime import date, timedelta

from app import Dori, Kategoriya, app, db, ogohlantirish_hisobla


def test_api_dorilar_royxat_qaytaradi():
    javob = app.test_client().get("/api/dorilar")
    assert javob.status_code == 200
    assert isinstance(javob.get_json(), list)


def test_muddati_otgan_dori_ogohlantirishda_chiqadi():
    with app.app_context():
        k = Kategoriya(nomi="Antibiotik")
        db.session.add(k)
        db.session.commit()
        d = Dori(
            nomi="Amoksitsillin",
            narx=12000,
            qoldiq=50,
            yaroqlilik_muddati=date.today() - timedelta(days=1),
            kategoriya_id=k.id,
        )
        db.session.add(d)
        db.session.commit()

        otgan, yaqin = ogohlantirish_hisobla(30)
        assert [x.nomi for x in otgan] == ["Amoksitsillin"]
        assert yaqin == []
