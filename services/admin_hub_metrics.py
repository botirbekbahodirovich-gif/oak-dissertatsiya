"""Admin hub ko'rsatkichlari — /admin/analytics yuqorisidagi kartalar uchun.

Har bir raqam mavjud jadvallardan so'rov bilan olinadi (hech narsa shablonda
qotirib yozilmaydi). Natija flask-caching'da CACHE_TTL soniya saqlanadi, shuning
uchun 38k+ qatorli `dissertations` ustidagi agregatlar har ochilishda qayta
hisoblanmaydi.

Har bir guruh o'z `try/except` ichida hisoblanadi: bitta jadval yo'q yoki
so'rov yiqilsa, faqat o'sha karta "xato" holatini oladi, qolganlari ishlaydi.

Karta holatlari:
  ok        — ma'lumot bor, navbat yo'q;
  attention — ko'rib chiqilishi kerak bo'lgan navbat bor (`pending` > 0);
  empty     — asosiy ko'rsatkichlar 0 (xizmat hali ishlatilmagan);
  error     — ko'rsatkichni olib bo'lmadi.
"""
from __future__ import annotations

import logging
from datetime import date, datetime

from extensions import cache

log = logging.getLogger(__name__)

CACHE_KEY = 'admin_hub_metrics_v1'
CACHE_TTL = 300

# Matnli `sana` (DD.MM.YYYY) — faqat to'g'ri formatdagi qatorlar sanaga
# aylantiriladi, aks holda to_date() butun so'rovni yiqitadi.
_SANA_OK = r"sana ~ '^[0-9]{2}\.[0-9]{2}\.[0-9]{4}$'"
_SANA = "to_date(sana, 'DD.MM.YYYY')"

_MONTHS_UZ = ('yan', 'fev', 'mar', 'apr', 'may', 'iyun',
              'iyul', 'avg', 'sen', 'okt', 'noy', 'dek')


def _one(cur, sql, params=None):
    cur.execute(sql, params or ())
    row = cur.fetchone()
    return row if row is not None else ()


def _m(label, value, hint=''):
    return {'label': label, 'value': int(value or 0), 'hint': hint}


# ── Guruhlar ─────────────────────────────────────────────────────────────────
# Har bir funksiya (metrics, pending) qaytaradi. `pending` — admin ko'rib
# chiqishi kerak bo'lgan yozuvlar soni (0 bo'lsa navbat yo'q).

def _dissertations(cur):
    total, new30 = _one(cur, """
        SELECT COUNT(*),
               COUNT(*) FILTER (WHERE first_seen_at >= NOW() - INTERVAL '30 days')
          FROM dissertations WHERE merged_into_id IS NULL""")
    (oak_pending,) = _one(cur, "SELECT COUNT(*) FROM oak_ingest_review WHERE status = 'pending'")
    (dq_open,) = _one(cur, "SELECT COUNT(*) FROM data_quality_issues WHERE status = 'open'")
    return ([_m('Jami yozuvlar', total), _m("30 kunda qo'shilgan", new30)],
            (oak_pending or 0) + (dq_open or 0))


def _profiles(cur):
    (claimed,) = _one(cur, "SELECT COUNT(*) FROM olim_profiles WHERE cabinet_user_id IS NOT NULL")
    users, users7 = _one(cur, """
        SELECT COUNT(*), COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days')
          FROM users""")
    return ([_m('Biriktirilgan profillar', claimed),
             _m('Foydalanuvchilar', users, f"7 kunda +{int(users7 or 0)}")], 0)


def _advisors(cur):
    advisors, councils = _one(cur, """
        SELECT COUNT(DISTINCT LOWER(TRIM(ilmiy_rahbar)))
                 FILTER (WHERE COALESCE(TRIM(ilmiy_rahbar), '') <> ''),
               COUNT(DISTINCT TRIM(ilmiy_kengash_raqami))
                 FILTER (WHERE COALESCE(TRIM(ilmiy_kengash_raqami), '') <> '')
          FROM dissertations WHERE merged_into_id IS NULL""")
    return ([_m('Ilmiy rahbarlar', advisors), _m('Ilmiy kengashlar', councils)], 0)


def _ai_topics(cur):
    (runs7,) = _one(cur, """SELECT COUNT(*) FROM topic_analysis_log
                             WHERE created_at >= NOW() - INTERVAL '7 days'""")
    req24, err24 = _one(cur, """
        SELECT COUNT(*), COUNT(*) FILTER (WHERE ok IS FALSE)
          FROM ai_request_log WHERE created_at >= NOW() - INTERVAL '24 hours'""")
    hint = f"{int(err24 or 0)} ta xato" if err24 else 'Xato yo\'q'
    return ([_m('7 kunda tahlil', runs7), _m("24 soatda AI so'rov", req24, hint)],
            int(err24 or 0))


def _articles(cur):
    (published,) = _one(cur, """SELECT COUNT(*) FROM scientific_articles
                                 WHERE publication_status = 'published'""")
    (sync_review,) = _one(cur, """
        SELECT COUNT(*) FROM article_metadata_syncs
         WHERE status = 'checked' AND review_change_count > 0
           AND applied_at IS NULL AND dismissed_at IS NULL""")
    (import_review,) = _one(cur, """
        SELECT COUNT(*) FROM article_import_items
         WHERE status IN ('ready_for_review', 'partial_metadata', 'retracted')""")
    pending = int(sync_review or 0) + int(import_review or 0)
    return ([_m('Nashr etilgan', published), _m("Ko'rib chiqish kutmoqda", pending)], pending)


def _journals(cur):
    total, suspect, pending = _one(cur, """
        SELECT COUNT(*) FILTER (WHERE is_active IS NOT FALSE),
               COUNT(*) FILTER (WHERE is_predatory IS TRUE),
               COUNT(*) FILTER (WHERE moderation_status = 'pending')
          FROM journals""")
    return ([_m('Faol jurnallar', total), _m('Shubhali', suspect)], int(pending or 0))


def _opportunities(cur):
    (grants,) = _one(cur, """
        SELECT COUNT(*) FROM grants WHERE is_active IS NOT FALSE
           AND (application_deadline IS NULL OR application_deadline >= CURRENT_DATE)""")
    conf_soon, conf_pending = _one(cur, """
        SELECT COUNT(*) FILTER (WHERE is_active IS NOT FALSE
                                  AND submission_deadline BETWEEN CURRENT_DATE
                                      AND CURRENT_DATE + 30),
               COUNT(*) FILTER (WHERE moderation_status = 'pending')
          FROM conferences""")
    (reminders,) = _one(cur, """
        SELECT COUNT(*) FROM smart_reminders
         WHERE is_active IS NOT FALSE AND deadline_date >= CURRENT_DATE""")
    return ([_m('Ochiq grantlar', grants),
             _m('30 kunda muddat', conf_soon, f"{int(reminders or 0)} ta faol eslatma")],
            int(conf_pending or 0))


def _builder(cur):
    total, active7 = _one(cur, """
        SELECT COUNT(*), COUNT(*) FILTER (WHERE updated_at >= NOW() - INTERVAL '7 days')
          FROM diss_projects""")
    return ([_m('Loyihalar', total), _m('7 kunda faol', active7)], 0)


def _kafedra(cur):
    made30, failed30 = _one(cur, """
        SELECT COUNT(*), COUNT(*) FILTER (WHERE status = 'failed')
          FROM generated_documents WHERE created_at >= NOW() - INTERVAL '30 days'""")
    return ([_m('30 kunda hujjat', made30), _m('Xato bilan tugagan', failed30)],
            int(failed30 or 0))


def _analytics(cur):
    visits, unique = _one(cur, """
        SELECT COUNT(*), COUNT(DISTINCT COALESCE(user_id::text, ip_address))
          FROM page_visits WHERE visited_at >= CURRENT_DATE""")
    (searches,) = _one(cur, """SELECT COUNT(*) FROM search_log
                                WHERE created_at >= NOW() - INTERVAL '7 days'""")
    return ([_m('Bugungi tashrif', visits, f"{int(unique or 0)} ta noyob"),
             _m('7 kunda qidiruv', searches)], 0)


def _courses(cur):
    (interest,) = _one(cur, "SELECT COUNT(*) FROM course_interest")
    (banners,) = _one(cur, """
        SELECT COUNT(*) FROM admin_broadcasts
         WHERE is_active IS TRUE AND (expires_at IS NULL OR expires_at > NOW())""")
    return ([_m('Kursga qiziqish', interest), _m('Faol bannerlar', banners)], 0)


def _premium(cur):
    (active,) = _one(cur, """
        SELECT COUNT(DISTINCT user_id) FROM user_entitlements
         WHERE entitlement = 'premium' AND valid_until > NOW()""")
    (paid30,) = _one(cur, """
        SELECT COUNT(*) FROM payments
         WHERE status = 'paid' AND paid_at >= NOW() - INTERVAL '30 days'""")
    return ([_m('Faol obunalar', active), _m("30 kunda to'lov", paid30)], 0)


def _content(cur):
    (news,) = _one(cur, "SELECT COUNT(*) FROM yangiliklar WHERE is_published IS TRUE")
    (blog,) = _one(cur, "SELECT COUNT(*) FROM blog_posts WHERE is_published IS TRUE")
    (vac,) = _one(cur, "SELECT COUNT(*) FROM vacancies WHERE is_published IS TRUE")
    return ([_m('Yangilik va blog', (news or 0) + (blog or 0)), _m('Vakansiyalar', vac)], 0)


GROUP_METRICS = {
    'dissertations': _dissertations,
    'profiles': _profiles,
    'advisors': _advisors,
    'ai_topics': _ai_topics,
    'articles': _articles,
    'journals': _journals,
    'opportunities': _opportunities,
    'builder': _builder,
    'kafedra': _kafedra,
    'analytics': _analytics,
    'courses': _courses,
    'premium': _premium,
    'content': _content,
}


# ── Yuqoridagi "platforma ustunliklari" paneli ───────────────────────────────

def _trend(now, prev):
    """Joriy davrni oldingisi bilan solishtiradi — strelka + matn (rang emas)."""
    now, prev = int(now or 0), int(prev or 0)
    if prev == 0:
        return {'dir': 'flat', 'label': "Taqqoslash uchun ma'lumot yo'q"} if now == 0 \
            else {'dir': 'up', 'label': "Oldingi 30 kunda yo'q edi"}
    pct = round((now - prev) * 100 / prev)
    if pct > 0:
        return {'dir': 'up', 'label': f"+{pct}% oldingi 30 kunga nisbatan"}
    if pct < 0:
        return {'dir': 'down', 'label': f"{pct}% oldingi 30 kunga nisbatan"}
    return {'dir': 'flat', 'label': "Oldingi 30 kun bilan teng"}


def _highlights(cur):
    total, phd, dsc, scholars, institutions = _one(cur, """
        SELECT COUNT(*),
               COUNT(*) FILTER (WHERE daraja = 'PhD'),
               COUNT(*) FILTER (WHERE daraja = 'DSc'),
               COUNT(DISTINCT LOWER(TRIM(olim))) FILTER (WHERE COALESCE(TRIM(olim), '') <> ''),
               COUNT(DISTINCT TRIM(muassasa)) FILTER (WHERE COALESCE(TRIM(muassasa), '') <> '')
          FROM dissertations WHERE merged_into_id IS NULL""")
    new30, prev30 = _one(cur, f"""
        SELECT COUNT(*) FILTER (WHERE d >  CURRENT_DATE - 30 AND d <= CURRENT_DATE),
               COUNT(*) FILTER (WHERE d >  CURRENT_DATE - 60 AND d <= CURRENT_DATE - 30)
          FROM (SELECT {_SANA} AS d FROM dissertations
                 WHERE merged_into_id IS NULL AND {_SANA_OK}) s""")
    cur.execute(f"""
        SELECT date_trunc('month', d)::date AS m, COUNT(*)
          FROM (SELECT {_SANA} AS d FROM dissertations
                 WHERE merged_into_id IS NULL AND {_SANA_OK}) s
         WHERE d >= (date_trunc('month', CURRENT_DATE) - INTERVAL '11 months')::date
           AND d <= CURRENT_DATE
         GROUP BY 1 ORDER BY 1""")
    by_month = {r[0]: int(r[1] or 0) for r in cur.fetchall()}

    # 12 oylik ketma-ketlik: bo'sh oylar ham 0 bilan chiqsin.
    today = date.today()
    months = []
    y, mth = today.year, today.month
    for _ in range(12):
        months.append(date(y, mth, 1))
        mth -= 1
        if mth == 0:
            y, mth = y - 1, 12
    months.reverse()
    peak = max([by_month.get(m, 0) for m in months] + [1])
    series = [{
        'label': f"{_MONTHS_UZ[m.month - 1]}",
        'title': f"{_MONTHS_UZ[m.month - 1]} {m.year}",
        'count': by_month.get(m, 0),
        'pct': round(by_month.get(m, 0) * 100 / peak),
        # Joriy oy hali tugamagan — past ustun "tushish" deb o'qilmasin.
        'partial': m == months[-1],
    } for m in months]

    kpis = [
        {'key': 'dissertations', 'tone': 'blue', 'label': 'Dissertatsiyalar', 'icon': 'bi-journal-text',
         'value': int(total or 0),
         'hint': f"PhD {int(phd or 0):,} · DSc {int(dsc or 0):,}".replace(',', ' ')},
        {'key': 'scholars', 'tone': 'green', 'label': 'Olimlar', 'icon': 'bi-people',
         'value': int(scholars or 0), 'hint': 'Bazadagi noyob mualliflar'},
        {'key': 'new_defenses', 'tone': 'amber', 'label': 'Yangi himoyalar', 'icon': 'bi-mortarboard',
         'value': int(new30 or 0), 'hint': "So'nggi 30 kun, e'lon sanasi bo'yicha",
         'trend': _trend(new30, prev30)},
        {'key': 'institutions', 'tone': 'navy', 'label': 'Muassasalar', 'icon': 'bi-bank',
         'value': int(institutions or 0), 'hint': 'Himoya bo\'lgan tashkilotlar'},
    ]
    return {'kpis': kpis, 'months': series,
            'months_total': sum(s['count'] for s in series)}


def _today(cur):
    visits, unique, online = _one(cur, """
        SELECT COUNT(*) FILTER (WHERE visited_at >= CURRENT_DATE),
               COUNT(DISTINCT COALESCE(user_id::text, ip_address))
                 FILTER (WHERE visited_at >= CURRENT_DATE),
               COUNT(DISTINCT COALESCE(user_id::text, ip_address))
                 FILTER (WHERE visited_at > NOW() - INTERVAL '5 minutes')
          FROM page_visits WHERE visited_at >= CURRENT_DATE - 6""")
    cur.execute("""
        SELECT visited_at::date, COUNT(*) FROM page_visits
         WHERE visited_at >= CURRENT_DATE - 6 GROUP BY 1 ORDER BY 1""")
    by_day = {r[0]: int(r[1] or 0) for r in cur.fetchall()}
    days = [date.fromordinal(date.today().toordinal() - i) for i in range(6, -1, -1)]
    peak = max([by_day.get(d, 0) for d in days] + [1])
    week = [{'label': d.strftime('%d.%m'), 'count': by_day.get(d, 0),
             'pct': round(by_day.get(d, 0) * 100 / peak)} for d in days]
    return {'visits': int(visits or 0), 'unique': int(unique or 0),
            'online': int(online or 0), 'week': week}


# ── Yig'uvchi ────────────────────────────────────────────────────────────────

def _safe(conn, fn):
    """fn(cur) ni bajaradi; xatoda tranzaksiyani tiklab None qaytaradi."""
    try:
        with conn.cursor() as cur:
            return fn(cur)
    except Exception:
        log.warning("admin hub ko'rsatkichi olinmadi: %s", getattr(fn, '__name__', fn),
                    exc_info=True)
        try:
            conn.rollback()
        except Exception:
            pass
        return None


def _group_state(result):
    if result is None:
        return {'state': 'error', 'metrics': [], 'pending': 0}
    metrics, pending = result
    if pending:
        state = 'attention'
    elif not any(m['value'] for m in metrics):
        state = 'empty'
    else:
        state = 'ok'
    return {'state': state, 'metrics': metrics, 'pending': int(pending or 0)}


def compute_hub_metrics(conn) -> dict:
    """Bitta ulanish orqali barcha ko'rsatkichlarni hisoblaydi (keshsiz)."""
    groups = {key: _group_state(_safe(conn, fn)) for key, fn in GROUP_METRICS.items()}
    return {
        'generated_at': datetime.now(),
        'highlights': _safe(conn, _highlights),
        'today': _safe(conn, _today),
        'groups': groups,
    }


def _error_payload() -> dict:
    return {
        'generated_at': datetime.now(),
        'highlights': None,
        'today': None,
        'groups': {key: {'state': 'error', 'metrics': [], 'pending': 0}
                   for key in GROUP_METRICS},
    }


def get_hub_metrics(refresh: bool = False) -> dict:
    """Keshdan (CACHE_TTL) yoki bazadan ko'rsatkichlar. Hech qachon xato otmaydi."""
    if not refresh:
        try:
            cached = cache.get(CACHE_KEY)
        except Exception:
            cached = None
        if cached:
            return cached
    try:
        from data import get_connection
        conn = get_connection()
    except Exception:
        log.warning("admin hub: bazaga ulanib bo'lmadi", exc_info=True)
        return _error_payload()
    try:
        payload = compute_hub_metrics(conn)
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass
    # Butunlay xato natija keshlanmaydi — keyingi ochilishda qayta uriniladi.
    if any(g['state'] != 'error' for g in payload['groups'].values()):
        try:
            cache.set(CACHE_KEY, payload, timeout=CACHE_TTL)
        except Exception:
            pass
    return payload
