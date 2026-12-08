from flask import Blueprint, jsonify
from flask_login import login_required
from collections import Counter, defaultdict
from datetime import datetime
from data import get_connection, query_dissertations, split_ixtisoslik
from extensions import cache
from utils.dissertation_stats import DEGREE_SQL

analytics_bp = Blueprint('analytics', __name__)


def _normalize_text(value):
    return str(value or "").strip()


def _parse_month(date_text):
    if not date_text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(date_text, fmt).strftime("%Y-%m")
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(date_text).strftime("%Y-%m")
    except Exception:
        return None


@analytics_bp.route('/stats-json')
@cache.cached(timeout=300, key_prefix='stats_json_v2')
def stats_json():
    sql = f'''
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE ({DEGREE_SQL}) = 'PhD') AS phd,
            COUNT(*) FILTER (WHERE ({DEGREE_SQL}) = 'DSc') AS dsc,
            COUNT(DISTINCT NULLIF(TRIM(muassasa), '')) AS muassasalar,
            COUNT(DISTINCT NULLIF(TRIM(olim), '')) AS olim,
            COUNT(DISTINCT NULLIF(TRIM(ilmiy_rahbar), '')) AS rahbarlar
        FROM dissertations d WHERE merged_into_id IS NULL
    '''
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            row = cur.fetchone()
            payload = {
                "total": row[0] or 0,
                "phd": row[1] or 0,
                "dsc": row[2] or 0,
                "muassasalar": row[3] or 0,
                "olim": row[4] or 0,
                "rahbarlar": row[5] or 0
            }
        payload["dsc_eski_tizim"] = _old_system_count(conn)
        return jsonify(payload)
    finally:
        conn.close()


def _old_system_count(conn):
    """2017 gacha bo'lgan bir bosqichli doktorlik (dissertations.eski_tizim,
    migration 030) — "dsc" ichida sanaladi, bu yerda alohida. Ustun hali
    qo'shilmagan bazada 0 (alohida tranzaksiya: asosiy javob buzilmaydi)."""
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM dissertations WHERE eski_tizim")
            return cur.fetchone()[0] or 0
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        return 0


@analytics_bp.route('/analytics-data')
@cache.cached(timeout=600, key_prefix='analytics_data')
def analytics_data():
    rows = query_dissertations("", "", "", "", "id", "asc")
    muassasa_counter = Counter(_normalize_text(row.get("Muassasa")) for row in rows if row.get("Muassasa"))
    daraja_counter = Counter(_normalize_text(row.get("Daraja")) for row in rows if row.get("Daraja"))
    top_muassasalar = [
        {"muassasa": name, "count": count}
        for name, count in muassasa_counter.most_common(20)
    ]
    daraja_counts = [
        {"daraja": name, "count": count}
        for name, count in daraja_counter.most_common()
    ]

    trend_counter = Counter()
    for row in rows:
        month = _parse_month(_normalize_text(row.get("Sana")))
        if month:
            trend_counter[month] += 1
    trend_data = [
        {"period": period, "count": trend_counter[period]}
        for period in sorted(trend_counter)
    ]

    # Split combined codes so a dissertation with "01.01.01 05.01.07" counts for BOTH.
    ixtisoslik_counter = Counter()
    for row in rows:
        for code in split_ixtisoslik(row.get("Ixtisoslik")):
            ixtisoslik_counter[code] += 1
    top_ixtisosliklar = [
        {"ixtisoslik": name, "count": count}
        for name, count in ixtisoslik_counter.most_common(15)
    ]

    supervisor_counter = Counter(_normalize_text(row.get("Ilmiy_rahbar")) for row in rows if row.get("Ilmiy_rahbar"))
    top_supervisors = [
        {"supervisor": name, "count": count}
        for name, count in supervisor_counter.most_common(10)
    ]

    top15_unis = [name for name, _ in muassasa_counter.most_common(15)]
    heatmap_counts = defaultdict(lambda: defaultdict(int))
    heatmap_darajalar = []
    for row in rows:
        muassasa = _normalize_text(row.get("Muassasa"))
        daraja = _normalize_text(row.get("Daraja"))
        if muassasa in top15_unis and daraja:
            heatmap_counts[muassasa][daraja] += 1
            if daraja not in heatmap_darajalar:
                heatmap_darajalar.append(daraja)

    heatmap = {
        "muassasalar": top15_unis,
        "darajalar": heatmap_darajalar,
        "data": [
            [heatmap_counts[muassasa].get(daraja, 0) for daraja in heatmap_darajalar]
            for muassasa in top15_unis
        ]
    }

    return jsonify({
        "top_muassasalar": top_muassasalar,
        "daraja_ratio": daraja_counts,
        "trend": trend_data,
        "top_ixtisosliklar": top_ixtisosliklar,
        "top_supervisors": top_supervisors,
        "heatmap": heatmap
    })


@analytics_bp.route('/api/faol')
@cache.cached(timeout=300, key_prefix='api_faol')
def faol():
    """Public endpoint — top 3 universities, supervisors, ixtisosliklar."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT muassasa, COUNT(*) AS cnt
                FROM dissertations
                WHERE merged_into_id IS NULL AND muassasa IS NOT NULL AND TRIM(muassasa) <> ''
                GROUP BY muassasa ORDER BY cnt DESC LIMIT 3
            """)
            unis = [{"name": r[0], "count": r[1]} for r in cur.fetchall()]

            cur.execute("""
                SELECT ilmiy_rahbar, COUNT(*) AS cnt
                FROM dissertations
                WHERE merged_into_id IS NULL AND ilmiy_rahbar IS NOT NULL AND TRIM(ilmiy_rahbar) <> ''
                GROUP BY ilmiy_rahbar ORDER BY cnt DESC LIMIT 3
            """)
            supervisors = [{"name": r[0], "count": r[1]} for r in cur.fetchall()]

            cur.execute("""
                SELECT ixtisoslik, COALESCE(MAX(ixtisoslik_nomi), '') AS nomi, COUNT(*) AS cnt
                FROM dissertations
                WHERE merged_into_id IS NULL AND ixtisoslik IS NOT NULL AND TRIM(ixtisoslik) <> ''
                GROUP BY ixtisoslik ORDER BY cnt DESC LIMIT 3
            """)
            ixtisosliklar = [{"code": r[0], "nomi": r[1], "count": r[2]} for r in cur.fetchall()]

        return jsonify({
            "universities": unis,
            "supervisors": supervisors,
            "ixtisosliklar": ixtisosliklar
        })
    finally:
        conn.close()
