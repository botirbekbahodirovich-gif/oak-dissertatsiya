"""/premium sahifasidagi "Bepul va Premium" jadvali — bitta ro'yxat.

Jadval soha bo'yicha qatorlardan iborat; Premium ustunidagi HAR BIR band uch
holatdan birida turadi va sahifada shu belgi bilan chiqadi:

  live — Premium cheklovi KODDA bor va ishlaydi (va'da bajariladi);
  open — funksiya ishlaydi, lekin hozircha hammaga ochiq; keyinroq Premium'ga
         o'tadi ("Hozircha hammaga ochiq · tez orada Premium'da");
  soon — kodda hali yo'q ("Tez kunda").

Bepul ustunidagi matn — tarif rejasi. Reja hali kodda qo'llanmagan bo'lsa,
`free_now` hozirgi haqiqiy holatni aytadi (masalan "hozircha cheklovsiz") va
sahifada reja yonida ko'rsatiladi.

Qoida: bajarilmaydigan va'da bo'lmasligi kerak — band kodda cheklangan
bo'lmasa `live` qo'yilmaydi. `live` bandlardagi sonlar (limit, narx) qo'lda
yozilmaydi: PRODUCTS / PREMIUM_PLANS va modul konstantalaridan olinadi.
Holat o'zgarganda (funksiya yopilganda yoki qurilganda) faqat shu fayl
yangilanadi. tests/test_premium_tariffs.py holatlarning kodga mosligini tekshiradi.
"""

LIVE, OPEN, SOON = 'live', 'open', 'soon'

STATUS_LABELS = {
    LIVE: 'Premium bilan ochiladi',
    OPEN: "Hozircha hammaga ochiq · tez orada Premium'da",
    SOON: 'Tez kunda',
}


def _item(text, status):
    return {'text': text, 'status': status}


def feature_rows():
    """Jadval qatorlari: {name, href, free, free_now, items:[{text, status}]}."""
    from blueprints.maqolalar import FREE_DAILY_LIMIT, PREMIUM_DAILY_SHIELD
    from blueprints.payments import PREMIUM_PLANS, fmt_som, price_som
    from blueprints.subscriptions import MAX_SUBSCRIPTIONS
    from blueprints.topic_analysis import FREE_MONTHLY_LIMIT

    week, month = PREMIUM_PLANS['week'], PREMIUM_PLANS['month']
    one = fmt_som(price_som('topic_analysis_1'))
    one_premium = fmt_som(price_som('topic_analysis_1_premium'))

    def row(name, href, free, items, free_now=''):
        return {'name': name, 'href': href, 'free': free, 'free_now': free_now, 'items': items}

    return [
        row('Dissertatsiyalar', '/dissertatsiyalar', "To'liq qidiruv, filtrlar", [
            _item('Excel/CSV eksport', SOON),
            _item('Qidiruvni saqlash', SOON)]),
        row('Olim profili', '/olimlar',
            "Asosiy ma'lumot, dissertatsiyalari, rahbari, shogirdlar soni", [
                _item('Ilmiy shajara', OPEN),
                _item('Opponentlik tarixi', OPEN),
                _item('Hamkorlik grafi', OPEN),
                _item('Reyting dinamikasi', SOON)]),
        row('Universitet profili', None, "Umumiy raqamlar, kengashlar ro'yxati", [
            _item('OTMlar bilan solishtirish', OPEN),
            _item('Rahbar va kengash yuklamasi', SOON)]),
        row('Kengashlar, rahbar topish', '/councils', "Qidiruv va ro'yxat", [
            _item('Kengashlar statistikasi (himoyalar soni)', OPEN),
            _item('Rahbarning shogirdlar statistikasi', OPEN),
            _item('Kengash yuklamasi', SOON)]),
        row('Tahlil (trendlar, klasterlar, xarita)', '/trends', 'Umumiy grafiklar', [
            _item("Hudud, ixtisoslik, yil bo'yicha filtr", SOON),
            _item('Eksport', SOON)]),
        row('Reyting va H-index', '/reyting', "Umumiy ro'yxat", [
            _item('Filtrlar', OPEN),
            _item("O'z o'rnini kuzatish", SOON)]),
        # "Mavzu pasporti" — alohida funksiya emas, shu tahlilning nomi.
        row('AI mavzu tahlili (Mavzu pasporti)', '/mavzu/tahlil',
            f"Oyiga {FREE_MONTHLY_LIMIT} ta (qisqa natija, AI xulosasiz)", [
                _item(f"Haftalik tarif: {week['analysis_limit']} ta / hafta; oylik va yillik: "
                      f"{month['analysis_limit']} ta / oy — to'liq natija, AI xulosa bilan", LIVE),
                _item('Mavzu noyobligining AI bahosi', LIVE)]),
        row('Dona mavzu tahlili', None, f"{one} so'm", [
            _item(f"{one_premium} so'm (tarif limitidan keyin)", LIVE)]),
        row('AI yordamchi', None, 'Kuniga 3 ta savol', [
            _item('Kuniga 30 ta savol', OPEN)],
            free_now='hozircha cheklovsiz'),
        row('Chuqur AI hisobot', None, "Yo'q", [
            _item('Haftalik tarif: 5 ta / hafta; oylik va yillik: 15 ta / oy', SOON)]),
        row('Maqolalar', '/maqolalar-tahlili', f"Kuniga {FREE_DAILY_LIMIT} ta qidiruv", [
            _item(f"Kuniga {PREMIUM_DAILY_SHIELD} ta qidiruv", LIVE),
            _item("O'zbekcha annotatsiya", SOON)]),
        row('Jurnal tekshiruvi', '/jurnal-tekshirish', 'Kuniga 3 ta', [
            _item('Cheksiz', OPEN)],
            free_now='hozircha cheklovsiz'),
        row('Grantlar, konferensiyalar, kurslar', '/grants', "To'liq ro'yxat", [
            _item('Muddat eslatmalari (Telegram)', OPEN)]),
        row('Kuzatuv va bildirishnomalar', None, '1 ta', [
            _item('20 tagacha', SOON)],
            free_now=f"hozircha hammaga {MAX_SUBSCRIPTIONS} ta"),
        row('Konstruktor, kafedra hujjatlari', '/workspace', '1 ta namuna', [
            _item('Konstruktor: cheksiz loyihalar', LIVE),
            _item("Kafedra hujjatlari: to'liq", OPEN)],
            free_now='Konstruktorda 1 ta loyiha; kafedra hujjatlari hozircha hammaga ochiq'),
        row('Antiplagiat', None, 'Tez kunda', [
            _item('Antiplagiat tekshiruvi', SOON)]),
    ]
