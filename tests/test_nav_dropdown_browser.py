"""Browser regression tests against a running local Olimlar app.

Install Playwright and its Chromium browser in the test environment, then run
NAV_TEST_BASE_URL=http://127.0.0.1:5000 python -m unittest tests.test_nav_dropdown_browser
"""
import os
import unittest

BASE_URL = os.getenv('NAV_TEST_BASE_URL', '').rstrip('/')


@unittest.skipUnless(BASE_URL, 'set NAV_TEST_BASE_URL to a local app')
class NavDropdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(channel=os.getenv('NAV_BROWSER_CHANNEL'))
        cls.addClassCleanup(cls.browser.close)

    def open_page(self, width=1440, touch=False):
        page = self.browser.new_page(viewport={'width': width, 'height': 900}, has_touch=touch)
        self.addCleanup(page.close)
        page.goto(BASE_URL + '/preparation', wait_until='domcontentloaded')
        return page

    def test_slow_pointer_crossing_to_university_link(self):
        page = self.open_page()
        trigger = page.locator('#ol-nav-btn-universitet')
        link = page.locator('#ol-nav-menu-universitet a').first
        trigger.hover()
        box = trigger.bounding_box()
        x, bottom = box['x'] + box['width'] / 2, box['y'] + box['height']
        # Pause just below the button, as a user reading the menu might.
        page.mouse.move(x, bottom + 2)
        page.wait_for_timeout(500)
        self.assertTrue(link.is_visible())
        link.click()
        page.wait_for_url(BASE_URL + '/universities', wait_until='commit')

    def test_briefly_crossing_a_sibling_keeps_the_original_menu(self):
        page = self.open_page()
        trigger = page.locator('#ol-nav-btn-universitet')
        menu = page.locator('#ol-nav-menu-universitet')
        trigger.hover()
        sibling = page.locator('#ol-nav-btn-olimlar').bounding_box()
        page.mouse.move(sibling['x'] + sibling['width'] - 2, sibling['y'] + sibling['height'] - 2)
        self.assertTrue(menu.is_visible())
        menu.locator('a').last.hover()
        page.wait_for_timeout(500)
        self.assertTrue(menu.is_visible())
        page.mouse.move(10, 450)
        menu.wait_for(state='hidden', timeout=1500)

    def test_hover_switches_to_university_and_opens_department_documents(self):
        page = self.open_page()
        page.locator('#ol-nav-btn-olimlar').hover()
        page.locator('#ol-nav-btn-universitet').hover()
        link = page.locator('#ol-nav-menu-universitet a[href="/kafedra/"]')
        link.wait_for(state='visible')
        self.assertFalse(page.locator('#ol-nav-menu-olimlar').is_visible())
        link.click()
        page.wait_for_url(BASE_URL + '/kafedra/', wait_until='commit')

    def test_click_and_keyboard(self):
        page = self.open_page()
        trigger = page.locator('#ol-nav-btn-universitet')
        menu = page.locator('#ol-nav-menu-universitet')
        trigger.hover()
        trigger.click()
        page.mouse.move(10, 450)
        page.wait_for_timeout(500)
        self.assertTrue(menu.is_visible())
        page.mouse.click(10, 450)
        self.assertFalse(menu.is_visible())
        trigger.focus()
        page.keyboard.press('ArrowDown')
        self.assertTrue(menu.locator('a').first.evaluate('el => el === document.activeElement'))
        page.keyboard.press('Escape')
        self.assertFalse(menu.is_visible())
        self.assertTrue(trigger.evaluate('el => el === document.activeElement'))
        page.keyboard.press('Enter')
        page.keyboard.press('Tab')
        page.keyboard.press('Tab')
        page.keyboard.press('Tab')
        self.assertFalse(menu.is_visible())

    def test_touch_navigation(self):
        for width in (390, 649, 767, 1023, 1280):
            with self.subTest(width=width):
                page = self.open_page(width=width, touch=True)
                if width < 1200:
                    page.locator('#ol-burger').tap()
                    drawer = page.locator('#ol-drawer')
                    drawer.get_by_role('button', name='Universitet', exact=True).tap()
                    link = drawer.locator('a[href="/universities"]')
                else:
                    page.locator('#ol-nav-btn-universitet').tap()
                    link = page.locator('#ol-nav-menu-universitet a').first
                self.assertTrue(link.is_visible())
                link.tap()
                page.wait_for_url(BASE_URL + '/universities', wait_until='commit')
