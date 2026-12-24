import unittest
from types import SimpleNamespace
from main_github import AggressiveCardScroll


class MigrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_denied_response_is_not_treated_as_empty_inventory(self):
        crawler = AggressiveCardScroll('728', '미성1차')
        for status in (403, 429):
            await crawler.handle_response(SimpleNamespace(
                url='https://fin.land.naver.com/front-api/v1/complex?complexNumber=728',
                status=status))
            self.assertIn(str(status), crawler.access_error)
            self.assertEqual(crawler.property_cards, [])

    async def test_unrelated_host_does_not_set_access_error(self):
        crawler = AggressiveCardScroll('728', '미성1차')
        await crawler.handle_response(SimpleNamespace(
            url='https://example.com/front-api', status=429))
        self.assertIsNone(crawler.access_error)


if __name__ == '__main__':
    unittest.main()
