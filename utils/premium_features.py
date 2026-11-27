"""/premium sahifasidagi "Bepul va Premium" jadvali — bitta ro'yxat.

Har bir qator uch holatdan birida:
  live — Premium cheklovi KODDA bor va ishlaydi (va'da bajariladi);
  open — funksiya ishlaydi, lekin hozircha hammaga ochiq; keyinroq Premium'ga
         o'tadi (sahifada shunday deb yoziladi, ✓ qo'yilmaydi);
  soon — kodda hali yo'q ("Tez kunda").

Qoida: jadvalga faqat shu uch holatga to'g'ri keladigan qator qo'shiladi —
bajarilmaydigan va'da bo'lmasligi kerak. Sonlar (limit, narx) qo'lda
yozilmaydi: PRODUCTS / PREMIUM_PLANS va modul konstantalaridan olinadi.
tests/test_premium_tariffs.py "live" qatorlarning kodga mosligini tekshiradi.
"""

LIVE, OPEN, SOON = 'live', 'open', 'soon'

# Hozircha hammaga ochiq, keyinroq Premium'ga o'tadigan funksiyalar: (nom, havola).
OPEN_FEATURES = (
    ('Ilmiy shajara', None),
    ('Opponentlik tarixi', None),
    ('Hamkorlik grafi', '/collaboration'),
    ('OTM solishtirish', None),
    ('Kengash yuklamasi', '/councils'),
    ('Rahbar statistikasi', '/rahbar-topish'),
    ('Reyting filtrlari', '/reyting'),
    ('AI yordamchi', None),
    ('Jurnal tekshiruvi', '/jurnal-tekshirish'),
    ('Kafedra hujjatlari', '/kafedra/'),
    ('Muddat eslatmalari', '/reminders'),
)

# Kodda hali yo'q funksiyalar.
SOON_FEATURES = (
    'Mavzu pasporti',
    'Chuqur AI hisobot',
    'Antiplagiat tekshiruvi',
    "Maqolalarning o'zbekcha annotatsiyasi",
)


def live_features():
    """Premium cheklovi kodda ishlaydigan qatorlar (sonlar koddan)."""
    from blueprints.maqolalar import FREE_DAILY_LIMIT, PREMIUM_DAILY_SHIELD
    from blueprints.payments import PREMIUM_PLANS, fmt_som, price_som
    from blueprints.topic_analysis import FREE_MONTHLY_LIMIT, FREE_SIMILAR_PREVIEW

    week, month = PREMIUM_PLANS['week'], PREMIUM_PLANS['month']
    return [
        {'name': 'AI mavzu tahlili', 'href': '/mavzu/tahlil',
         'free': f"Oyiga {FREE_MONTHLY_LIMIT} ta, qisqa natija "
                 f"(eng yaqin {FREE_SIMILAR_PREVIEW} ta ish, AI xulosasiz)",
         'premium': f"Haftalik tarif: {week['analysis_limit']} ta / hafta. "
                    f"Oylik va yillik: {month['analysis_limit']} ta / oy. "
                    "To'liq natija, AI xulosa bilan"},
        {'name': "Qo'shimcha mavzu tahlili (dona)", 'href': None,
         'free': f"{fmt_som(price_som('topic_analysis_1'))} so'm",
         'premium': f"{fmt_som(price_som('topic_analysis_1_premium'))} so'm "
                    "(tarif limitidan keyin)"},
        {'name': 'Mavzu noyobligi — AI baho', 'href': '/compare',
         'free': None, 'premium': True},
        {'name': 'Maqolalar tahlili (OpenAlex)', 'href': '/maqolalar-tahlili',
         'free': f"Kuniga {FREE_DAILY_LIMIT} ta qidiruv",
         'premium': f"Kuniga {PREMIUM_DAILY_SHIELD} tagacha"},
        {'name': 'Dissertatsiya konstruktori', 'href': '/workspace',
         'free': '1 ta loyiha', 'premium': 'Cheksiz loyihalar'},
    ]


def feature_groups():
    """Shablon uchun: [{status, title, note, rows:[{name, href, free, premium}]}]."""
    return [
        {'status': LIVE, 'title': 'Premium bilan ochiladi', 'note': '',
         'rows': live_features()},
        {'status': OPEN, 'title': 'Hozircha hammaga ochiq',
         'note': "Bu vositalar hozir bepul ishlaydi. Tez orada ular Premium "
                 "tarkibiga o'tadi.",
         'rows': [{'name': name, 'href': href} for name, href in OPEN_FEATURES]},
        {'status': SOON, 'title': 'Tez kunda',
         'note': "Bu imkoniyatlar ustida ishlayapmiz — hozircha mavjud emas.",
         'rows': [{'name': name, 'href': None} for name in SOON_FEATURES]},
    ]
