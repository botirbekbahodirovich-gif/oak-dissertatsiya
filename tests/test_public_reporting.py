"""Regression coverage for public statistics. Database tests use temporary tables only."""
import os
import unittest
from unittest.mock import Mock, patch

import psycopg2
from flask import Flask

from blueprints import map as research_map


class MapTests(unittest.TestCase):
    def test_unavailable_is_distinct_from_an_empty_dataset(self):
        app = Flask(__name__)
        app.register_blueprint(research_map.map_bp)
        client = app.test_client()
        with patch('blueprints.reyting._build_rating', return_value={'orgs': []}):
            response = client.get('/api/regions/stats')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json['Khorezm']['dissertations'], 0)
        with patch('blueprints.reyting._build_rating', side_effect=RuntimeError('unavailable')):
            self.assertEqual(client.get('/api/regions/stats').status_code, 503)


class LocationTests(unittest.TestCase):
    def test_regional_campus_takes_precedence_over_parent_name(self):
        from app import detect_uni_city_region
        self.assertEqual(detect_uni_city_region('Toshkent universiteti Urganch filiali'),
                         ('Urganch', 'Xorazm'))

    def test_superseded_dissertation_redirects(self):
        from data import data_bp
        app = Flask(__name__)
        app.register_blueprint(data_bp)
        with patch('data.get_dissertation_detail_by_id', return_value={'merged_into_id': '27'}):
            response = app.test_client().get('/dissertation/12')
        self.assertEqual((response.status_code, response.location), (301, '/dissertation/27'))

    def test_institution_location_in_both_scripts(self):
        from app import detect_uni_city_region
        for name in ('Урганч давлат университети', 'Urganch davlat universiteti'):
            self.assertEqual(detect_uni_city_region(name), ('Urganch', 'Xorazm'))
        self.assertEqual(detect_uni_city_region('Unknown institute'), ('', ''))
        self.assertEqual(detect_uni_city_region('Тошкент давлат университети'),
                         ('Toshkent', 'Toshkent'))


@unittest.skipUnless(os.environ.get('TEST_DATABASE_URL'), 'temporary PostgreSQL required')
class ReportDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = psycopg2.connect(os.environ['TEST_DATABASE_URL'])
        self.addCleanup(self.db.close)
        self.cur = self.db.cursor()
        self.cur.execute("""
            CREATE TEMP TABLE dissertations (
                id integer, sana text, olim text, muassasa text, institution_id bigint,
                merged_into_id integer, daraja text, mavzu text, ixtisoslik text,
                ilmiy_rahbar text, oak_id text, link text);
            INSERT INTO dissertations VALUES
                (1,'01.12.2026','A','First',1,NULL,'фан доктори'),
                (2,'2024-01-12','A','Variant',1,NULL,'фалсафа доктори (PhD)'),
                (3,'31.12.1999','B','First',1,1,'DSc'),
                (4,NULL,NULL,NULL,NULL,NULL,NULL);
            CREATE TEMP TABLE institution_map (cyrillic_name text, latin_name text,
                canonical_name text, is_active boolean);
            CREATE TEMP TABLE institutions (id bigint, is_active boolean, merged_into_id bigint);
            INSERT INTO institutions VALUES (1,true,NULL);
            CREATE TEMP TABLE grants (is_active boolean, application_deadline date);
            CREATE TEMP TABLE users (id integer);
        """)
        # Application helpers close pooled connections after each query; keep the
        # temporary tables on this test's connection until tearDown.
        conn = Mock(wraps=self.db)
        conn.close.side_effect = lambda: None
        self.db.commit()
        self.enterContext(patch('data.get_connection', return_value=conn))

    def test_catalog_and_university_years(self):
        from data import _distinct_years, _YEAR_EXPR
        from blueprints.univer import _YEAR_EXPR as university_year
        for expr in (_YEAR_EXPR, university_year):
            self.cur.execute(f'SELECT {expr} FROM dissertations d ORDER BY id')
            self.assertEqual([r[0] for r in self.cur], ['2026', '2024', '1999', None])
        self.assertEqual(_distinct_years(), ['2026', '2024'])

    def test_profile_totals_agree_with_linked_directory_region(self):
        import app
        from blueprints.content import university_profile

        self.cur.execute("ALTER TABLE institution_map ADD COLUMN region text, ADD COLUMN category text")
        self.cur.execute("""INSERT INTO institution_map VALUES
            ('First', 'first', 'First', true, 'Xorazm', 'universitet'),
            ('Variant', 'variant', 'First', true, 'Xorazm', 'universitet')""")
        self.enterContext(app.app.test_request_context('/university/First'))
        self.enterContext(patch('app._find_university', return_value=None))
        self.enterContext(patch('blueprints.univer.get_public_profile_context', return_value={}))
        self.enterContext(patch('blueprints.ranking.get_institution_h_index', return_value=None))
        self.enterContext(patch('blueprints.content.matched_photo_url', return_value=None))
        render = self.enterContext(patch('blueprints.content.render_template'))
        university_profile('First')
        result = render.call_args.kwargs
        self.assertEqual(result['uni']['region'], 'Xorazm')
        self.assertEqual(result['stats']['total'], 2)
        self.assertEqual((result['stats']['phd'], result['stats']['dsc']), (1, 1))
        self.assertEqual(result['by_year'], [{'year': '2024', 'count': 1},
                                             {'year': '2026', 'count': 1}])

    def test_network_shows_only_active_mentorships_in_requested_year(self):
        from data import data_bp
        self.cur.execute("UPDATE dissertations SET ilmiy_rahbar='Mentor' WHERE id IN (1, 3)")
        app = Flask(__name__)
        app.register_blueprint(data_bp)
        response = app.test_client().get('/api/v1/network?year_from=1990&year_to=2027')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([e['year'] for e in response.json['edges'] if e['rel'] == 'mentorship'],
                         [2026])

    def test_degree_buckets_agree_across_reports(self):
        import app
        import analytics
        from blueprints.reyting import _classify
        from utils.dissertation_stats import DEGREE_SQL
        labels = [('фан доктори', 'dsc'), ('фалсафа доктори (PhD)', 'phd'),
                  ('Ph.D', 'phd'), ('fanlari doktori', 'dsc'), ('', 'other')]
        for label, expected in labels:
            self.cur.execute(f'SELECT {DEGREE_SQL} FROM (SELECT %s::text AS daraja) d', (label,))
            self.assertEqual(self.cur.fetchone()[0].lower(), expected)
            self.assertEqual(_classify(label), expected)
        with app.app.test_request_context(), patch('analytics.get_connection', return_value=Mock(wraps=self.db)):
            stats = analytics.stats_json.__wrapped__().get_json()
            self.assertEqual((stats['phd'], stats['dsc']), (1, 1))

    def test_home_and_catalog_use_active_records(self):
        from app import get_homepage_stats
        from data import count_dissertations, query_dissertations
        with patch('app._HOMEPAGE_STATS_CACHE', {'ts': 0, 'data': None}):
            stats = get_homepage_stats()
        self.assertEqual(stats['dissertations'], 3)
        self.assertEqual(stats['universities'], 1)
        self.assertEqual(count_dissertations('', '', '', ''), 3)
        rows = query_dissertations('', '', '', '')
        self.assertEqual({r['id'] for r in rows}, {1, 2, 4})

    def test_latin_institution_link_only_redirects_unique_matches(self):
        from app import _resolve_institution_redirect
        self.cur.execute("""INSERT INTO institution_map VALUES
            ('Урганч давлат университети','urganch davlat universiteti',NULL,TRUE)""")
        with self.db.cursor() as cur:
            self.assertEqual(_resolve_institution_redirect(cur, 'Urganch davlat universiteti'),
                             'Урганч давлат университети')
            self.assertIsNone(_resolve_institution_redirect(cur, 'Урганч давлат университети'))
            cur.execute("""INSERT INTO institution_map VALUES
                ('Different institution','urganch davlat universiteti',NULL,TRUE)""")
            self.assertIsNone(_resolve_institution_redirect(cur, 'Urganch davlat universiteti'))
