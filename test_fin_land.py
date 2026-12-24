import unittest
from fin_land import collect_pages, unpack_page, legacy_article, FinLandError, AccessDenied, manwon


def article(number='1', trade='A1', amount=1500000000):
    return {'articleNumber': number, 'tradeType': trade, 'dongName': '101',
            'priceInfo': {'dealPrice': amount, 'warrantyPrice': amount, 'rentPrice': 1200000},
            'spaceInfo': {'supplySpace': 112.4, 'exclusiveSpace': 84.9},
            'articleDetail': {'floorInfo': '10/20', 'direction': 'EE'},
            'brokerInfo': {'brokerageName': '테스트업소', 'cpId': 'NEONET'},
            'verificationInfo': {'verificationType': 'OWNER', 'articleConfirmDate': '2026-12-24'}}


def page(number='1', more=False, cursor=None, total=1):
    return {'isSuccess': True, 'result': {'list': [{'representativeArticleInfo': article(number)}],
            'hasNextPage': more, 'lastInfo': cursor, 'seed': 'same-seed', 'totalCount': total}}


class NormalizationTests(unittest.TestCase):
    def test_price_units_and_fields(self):
        raw = legacy_article(article())
        self.assertEqual(raw['dealOrWarrantPrc'], '150000')
        self.assertEqual(raw['area1'], 112.4)
        self.assertEqual(raw['articleConfirmYmd'], '20261224')
        self.assertEqual(raw['direction'], '동향')
        self.assertNotIn('tradeCheckedByOwner', raw)

    def test_zero_deposit_and_fractional_manwon(self):
        self.assertEqual(legacy_article(article(trade='B2', amount=0))['dealOrWarrantPrc'], '0')
        self.assertEqual(manwon(1234500), '123.45')
        self.assertEqual(manwon(None), '')

    def test_group_expands_all_ads_and_deduplicates_representative(self):
        payload = page()
        payload['result']['list'][0]['duplicatedArticleInfo'] = {
            'realtorCount': 2, 'articleInfoList': [article(), article('2')],
            'representativePriceInfo': {'dealPrice': {'minPrice': 1500000000, 'maxPrice': 1800000000}}}
        _, ads = unpack_page(payload)
        self.assertEqual([x['articleNo'] for x in ads], ['1', '2'])
        self.assertEqual(ads[0]['sameAddrMaxPrc'], '180000')

    def test_missing_group_members_fails_closed(self):
        payload = page()
        payload['result']['list'][0]['duplicatedArticleInfo'] = {'realtorCount': 2}
        with self.assertRaisesRegex(FinLandError, '광고 누락'):
            unpack_page(payload)

    def test_failure_envelope_is_not_empty_inventory(self):
        with self.assertRaises(AccessDenied):
            unpack_page({'detailCode': 'TOO_MANY_REQUESTS'})
        with self.assertRaises(FinLandError):
            unpack_page({'isSuccess': True, 'result': {}})


class PaginationTests(unittest.IsolatedAsyncioTestCase):
    async def test_cursor_and_seed_are_sent_and_all_pages_collected(self):
        requests = []
        async def fetch(body):
            requests.append(body)
            return page('1', True, [1, '1'], 2) if len(requests) == 1 else page('2', total=2)
        result = await collect_pages(fetch, '728', '미성1차')
        self.assertEqual(len(result), 2)
        self.assertEqual(requests[0]['lastInfo'], [])
        self.assertEqual(requests[1]['lastInfo'], [1, '1'])
        self.assertEqual(requests[1]['seed'], 'same-seed')

    async def test_repeated_page_is_not_success(self):
        async def fetch(body):
            return page('1', True, [1, '1'], 2)
        with self.assertRaisesRegex(FinLandError, '커서'):
            await collect_pages(fetch, '728', '미성1차')

    async def test_short_last_page_is_not_success(self):
        async def fetch(body):
            return page(total=2)
        with self.assertRaisesRegex(FinLandError, '목록 누락'):
            await collect_pages(fetch, '728', '미성1차')

    async def test_denial_does_not_retry(self):
        calls = []
        async def fetch(body):
            calls.append(body)
            return {'detailCode': 'TOO_MANY_REQUESTS'}
        with self.assertRaises(AccessDenied):
            await collect_pages(fetch, '728', '미성1차')
        self.assertEqual(len(calls), 1)


if __name__ == '__main__':
    unittest.main()
