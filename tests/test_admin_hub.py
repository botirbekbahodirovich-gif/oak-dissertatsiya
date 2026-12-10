# -*- coding: utf-8 -*-
"""Admin hub (/admin/analytics yuqorisi) — kirish huquqi, 13 guruh, holatlar.

Haqiqiy bazasiz ishlaydi: /admin/analytics ning eski so'rovlari uchun
qalbaki ulanish beriladi, hub ko'rsatkichlari esa `get_hub_metrics` ni
almashtirish orqali boshqariladi.
"""
import os
import re
import unittest
from contextlib import contextmanager
from datetime import datetime
from unittest import mock

os.environ.setdefault('APP_ENV', 'testing')
os.environ.setdefault('SESSION_SECRET', 'admin-hub-test-secret')

from app import app, login_manager  # noqa: E402
from services import admin_hub_metrics as hub_mod  # noqa: E402
from utils.navigation import ADMIN_SERVICE_GROUPS, ADMIN_SERVICES  # noqa: E402

HUB_TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'templates', 'components', 'admin_services_grid.html')


class _FakeUser:
    is_authenticated = True
    is_active = True
    is_anonymous = False

    def __init__(self, is_admin):
        self.id = 1
        self.username = 'hubadmin' if is_admin else 'oddiy'
        self.email = 'x@example.test'
        self.is_admin = is_admin

    def get_id(self):
        return '1'


class _ZeroCursor:
    """admin_analytics'ning eski so'rovlari uchun: har bir COUNT 0, ro'yxatlar bo'sh."""

    def __init__(self, fail_on=()):
        self.fail_on = fail_on

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        for needle in self.fail_on:
            if needle in sql:
                raise RuntimeError('jadval yo\'q: ' + needle)
        # SELECT ro'yxatidagi har bir COUNT(...) — bitta ustun. admin_analytics'ning
        # eski so'rovlari fetchone()[0] ni o'qiydi, shuning uchun kamida 1 ta.
        self._width = max(sql.count('COUNT('), 1)

    def fetchone(self):
        return (0,) * getattr(self, '_width', 1)

    def fetchall(self):
        return []


class _ZeroConnection:
    def __init__(self, fail_on=()):
        self.fail_on = fail_on
        self.rollbacks = 0

    def cursor(self):
        return _ZeroCursor(self.fail_on)

    def rollback(self):
        self.rollbacks += 1

    def commit(self):
        pass

    def close(self):
        pass


def _payload(states):
    """Har bir guruh uchun berilgan holatli sun'iy ko'rsatkichlar."""
    groups = {}
    for g in ADMIN_SERVICE_GROUPS:
        state = states.get(g.key, 'ok')
        if state == 'error':
            groups[g.key] = {'state': 'error', 'metrics': [], 'pending': 0}
            continue
        value = 0 if state == 'empty' else 1234
        groups[g.key] = {
            'state': state,
            'metrics': [{'label': f'{g.key}-birinchi', 'value': value, 'hint': ''},
                        {'label': f'{g.key}-ikkinchi', 'value': value, 'hint': ''}],
            'pending': 7 if state == 'attention' else 0,
        }
    return {
        'generated_at': datetime(2026, 12, 9, 10, 30),
        'highlights': {
            'kpis': [
                {'key': 'dissertations', 'label': 'Dissertatsiyalar', 'icon': 'bi-journal-text',
                 'value': 38283, 'hint': 'PhD · DSc'},
                {'key': 'new_defenses', 'label': 'Yangi himoyalar', 'icon': 'bi-mortarboard',
                 'value': 120, 'hint': '30 kun',
                 'trend': {'dir': 'up', 'label': '+20% oldingi 30 kunga nisbatan'}},
            ],
            'months': [{'label': 'dek', 'title': 'dek 2026', 'count': 5, 'pct': 100}],
            'months_total': 5,
        },
        'today': {'visits': 10, 'unique': 4, 'online': 1,
                  'week': [{'label': '09.12', 'count': 10, 'pct': 100}]},
        'groups': groups,
    }


class AdminHubTestCase(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self._orig_loader = login_manager._user_callback
        self._orig_protection = login_manager.session_protection
        login_manager.session_protection = None

    def tearDown(self):
        login_manager._user_callback = self._orig_loader
        login_manager.session_protection = self._orig_protection

    def login(self, is_admin):
        user = _FakeUser(is_admin)
        login_manager._user_callback = lambda uid: user
        with self.client.session_transaction() as sess:
            sess['_user_id'] = '1'
            sess['_fresh'] = True

    @contextmanager
    def hub(self, payload):
        with mock.patch('data.get_connection', return_value=_ZeroConnection()), \
                mock.patch.object(hub_mod, 'get_hub_metrics', return_value=payload):
            yield

    def get_hub(self, payload):
        self.login(is_admin=True)
        with self.hub(payload):
            response = self.client.get('/admin/analytics')
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)


class AccessTests(AdminHubTestCase):
    def test_anonymous_is_sent_to_login(self):
        response = self.client.get('/admin/analytics', follow_redirects=False)
        self.assertIn(response.status_code, (302, 401))
        self.assertNotIn('ol-admin-hub', response.get_data(as_text=True))

    def test_non_admin_gets_403_and_no_metrics_are_computed(self):
        self.login(is_admin=False)
        with mock.patch.object(hub_mod, 'get_hub_metrics') as getter:
            response = self.client.get('/admin/analytics')
        self.assertEqual(response.status_code, 403)
        getter.assert_not_called()

    def test_admin_sees_the_hub(self):
        html = self.get_hub(_payload({}))
        self.assertIn('class="ol-admin-hub"', html)
        self.assertIn('Xush kelibsiz, hubadmin', html)


class GroupRenderingTests(AdminHubTestCase):
    def test_every_group_renders_with_title_metrics_and_links(self):
        html = self.get_hub(_payload({}))
        rendered = re.findall(r'data-group="([a-z_]+)"', html)
        self.assertEqual(rendered, [g.key for g in ADMIN_SERVICE_GROUPS])
        for g in ADMIN_SERVICE_GROUPS:
            self.assertIn(f'id="ah-{g.key}">{g.title}</h3>', html.replace('&#39;', "'"), g.key)
            self.assertIn(f'{g.key}-birinchi', html, g.key)
            for link in g.links:
                self.assertIn(f'href="{link.href}"', html, (g.key, link.href))

    def test_states_render_with_text_not_colour_only(self):
        html = self.get_hub(_payload({
            'dissertations': 'attention', 'builder': 'empty', 'kafedra': 'error',
        })).replace('&#39;', "'")
        self.assertIn('data-group="dissertations" data-state="attention"', html)
        self.assertIn("Ko'rib chiqish: 7", html)
        self.assertIn('Dissertatsiyalar bazasi — 7 ta', html)   # navbatlar qatori
        self.assertIn('data-group="builder" data-state="empty"', html)
        self.assertIn("Hali ma'lumot yo'q", html)
        self.assertIn('data-group="kafedra" data-state="error"', html)
        self.assertIn("Ko'rsatkichni olib bo'lmadi", html)
        self.assertIn('Ishlayapti', html)

    def test_single_h1_from_page_header(self):
        html = self.get_hub(_payload({}))
        self.assertEqual(len(re.findall(r'<h1\b', html)), 1)
        self.assertIn('ol-page-header__title">Admin panel</h1>', html)

    def test_more_than_three_links_fold_into_yana(self):
        html = self.get_hub(_payload({}))
        content = next(g for g in ADMIN_SERVICE_GROUPS if g.key == 'content')
        self.assertIn(f'Yana {len(content.links) - 3}', html)
        self.assertIn('<details class="ol-admin-hub__more">', html)

    def test_glass_icon_uses_group_tone(self):
        html = self.get_hub(_payload({}))
        premium = next(g for g in ADMIN_SERVICE_GROUPS if g.key == 'premium')
        self.assertIn(f'ol-admin-hub__gicon--{premium.tone}', html)

    def test_current_month_is_marked_partial(self):
        payload = _payload({})
        payload['highlights']['months'][0]['partial'] = True
        html = self.get_hub(payload).replace('&#39;', "'")
        self.assertIn('ol-admin-hub__month--partial', html)
        self.assertIn('oy davom etmoqda', html)

    def test_empty_cards_are_compact_with_one_shared_note(self):
        html = self.get_hub(_payload({'builder': 'empty', 'kafedra': 'empty'})).replace('&#39;', "'")
        self.assertIn('ol-admin-hub__metrics--compact', html)
        self.assertEqual(html.count("Hali ma'lumot yo'q"), 1)
        self.assertIn('2 ta xizmat hozircha ishlatilmagan', html)

    def test_no_queue_shows_success_message(self):
        html = self.get_hub(_payload({})).replace('&#39;', "'")
        self.assertIn("Ko'rib chiqiladigan navbat yo'q", html)

    def test_highlights_and_today_render_and_degrade(self):
        html = self.get_hub(_payload({}))
        self.assertIn('38 283', html)
        self.assertIn('+20% oldingi 30 kunga nisbatan', html)
        payload = _payload({})
        payload['highlights'] = None
        payload['today'] = None
        html = self.get_hub(payload).replace('&#39;', "'")
        self.assertIn("Asosiy ko'rsatkichlarni bazadan olib bo'lmadi", html)
        self.assertIn("Tashrif ma'lumotini olib bo'lmadi", html)


class MetricsModuleTests(unittest.TestCase):
    def test_every_group_has_a_metrics_function(self):
        self.assertEqual(len(ADMIN_SERVICE_GROUPS), 13)
        self.assertEqual({g.key for g in ADMIN_SERVICE_GROUPS}, set(hub_mod.GROUP_METRICS))

    def test_every_existing_admin_service_link_is_kept_in_a_group(self):
        grouped = {link.href for g in ADMIN_SERVICE_GROUPS for link in g.links}
        missing = [i.href for i in ADMIN_SERVICES if i.href not in grouped]
        self.assertEqual(missing, [])

    def test_one_failing_table_only_breaks_its_own_card(self):
        conn = _ZeroConnection(fail_on=('topic_analysis_log',))
        payload = hub_mod.compute_hub_metrics(conn)
        self.assertEqual(payload['groups']['ai_topics']['state'], 'error')
        self.assertEqual(payload['groups']['builder']['state'], 'empty')
        self.assertGreaterEqual(conn.rollbacks, 1)
        self.assertIsNotNone(payload['highlights'])

    def test_database_outage_returns_error_cards_and_is_not_cached(self):
        with mock.patch('data.get_connection', side_effect=RuntimeError('db yo\'q')), \
                mock.patch.object(hub_mod.cache, 'get', return_value=None), \
                mock.patch.object(hub_mod.cache, 'set') as setter:
            payload = hub_mod.get_hub_metrics()
        self.assertTrue(all(g['state'] == 'error' for g in payload['groups'].values()))
        self.assertIsNone(payload['highlights'])
        setter.assert_not_called()

    def test_successful_result_is_cached(self):
        with mock.patch('data.get_connection', return_value=_ZeroConnection()), \
                mock.patch.object(hub_mod.cache, 'get', return_value=None), \
                mock.patch.object(hub_mod.cache, 'set') as setter:
            hub_mod.get_hub_metrics()
        setter.assert_called_once()
        self.assertEqual(setter.call_args.kwargs.get('timeout'), hub_mod.CACHE_TTL)

    def test_cached_value_skips_the_database(self):
        cached = _payload({})
        with mock.patch.object(hub_mod.cache, 'get', return_value=cached), \
                mock.patch('data.get_connection') as conn:
            self.assertIs(hub_mod.get_hub_metrics(), cached)
        conn.assert_not_called()

    def test_trend_is_described_in_words(self):
        self.assertEqual(hub_mod._trend(120, 100)['dir'], 'up')
        self.assertIn('+20%', hub_mod._trend(120, 100)['label'])
        self.assertEqual(hub_mod._trend(80, 100)['dir'], 'down')
        self.assertEqual(hub_mod._trend(0, 0)['dir'], 'flat')


class DesignContractTests(unittest.TestCase):
    """Gibrid istisno faqat blur bilan cheklangan: raw rang, gradient, soya yo'q."""

    def setUp(self):
        with open(HUB_TEMPLATE, encoding='utf-8') as fh:
            self.src = fh.read()

    def test_no_raw_colours_gradients_or_shadows(self):
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,8}\b', self.src))
        self.assertIsNone(re.search(r'rgba?\(|hsla?\(', self.src))
        self.assertIsNone(re.search(r'-gradient\(', self.src))
        self.assertNotIn('box-shadow', self.src)
        self.assertNotIn('!important', self.src)
        self.assertNotIn('prefers-color-scheme', self.src)

    def test_no_hardcoded_admin_links(self):
        hrefs = re.findall(r'href="([^"{]+)"', self.src)
        self.assertEqual(hrefs, ['?refresh=1'])


if __name__ == '__main__':
    unittest.main()
