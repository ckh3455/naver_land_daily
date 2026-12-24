import copy
import unittest

from browser_capture import validate_capture, validate_captured_pages
from fin_land import AccessDenied, FinLandError
from test_fin_land import page


def capture(number='1', more=False, cursor=None, request_cursor=None, total=1):
    payload = page(number, more, cursor, total)
    payload['result']['list'][0]['representativeArticleInfo']['complexNumber'] = 728
    return {'path': '/front-api/v1/complex/article/list', 'status': 200,
            'request': {'complexNumber': '728', 'tradeTypes': [], 'pyeongTypes': [],
                        'dongNumbers': [], 'lastInfo': request_cursor or [], 'seed': 'same-seed'},
            'data': payload}


class CaptureValidationTests(unittest.TestCase):
    def test_entire_complex_request_is_accepted(self):
        self.assertIsInstance(validate_capture(capture(), '728'), dict)

    def test_filtered_inventory_is_not_daily_total(self):
        data = capture()
        data['request']['tradeTypes'] = ['A1']
        with self.assertRaisesRegex(FinLandError, '전체 매물'):
            validate_capture(data, '728')

    def test_different_complex_is_not_mixed(self):
        data = capture()
        data['data']['result']['list'][0]['representativeArticleInfo']['complexNumber'] = 742
        with self.assertRaisesRegex(FinLandError, '응답 단지'):
            validate_capture(data, '728')

    def test_denied_page_is_not_zero_inventory(self):
        data = capture()
        data['status'] = 429
        with self.assertRaises(AccessDenied):
            validate_capture(data, '728')


class CapturedPagingTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_response_chain(self):
        pages = [capture('1', True, [1, '1'], total=2),
                 capture('2', request_cursor=[1, '1'], total=2)]
        self.assertEqual(len(await validate_captured_pages(pages, '728', '미성1차')), 2)

    async def test_missing_first_page_is_rejected(self):
        with self.assertRaisesRegex(FinLandError, '페이지 누락'):
            await validate_captured_pages([capture('2', request_cursor=[1, '1'], total=2)], '728', '미성1차')

    async def test_inconsistent_seed_is_rejected(self):
        pages = [capture('1', True, [1, '1'], total=2),
                 capture('2', request_cursor=[1, '1'], total=2)]
        pages[1]['request']['seed'] = 'different-seed'
        with self.assertRaisesRegex(FinLandError, 'seed'):
            await validate_captured_pages(pages, '728', '미성1차')


if __name__ == '__main__':
    unittest.main()
