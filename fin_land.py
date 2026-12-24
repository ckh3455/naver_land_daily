"""fin.land 목록을 기존 개별 광고 형식으로 변환한다.

일반 브라우저 세션만 사용하며 요청 거절 시 재시도하지 않는다.
목록 누락이나 커서 정체는 전체 실행 실패로 처리해 기존 시트를 보존한다.
"""
import asyncio
import json
from datetime import datetime
from decimal import Decimal

from playwright.async_api import async_playwright

BASE = 'https://fin.land.naver.com'
LIST_PATH = '/front-api/v1/complex/article/list'
TRADES = {'A1': '매매', 'B1': '전세', 'B2': '월세', 'B3': '단기임대'}
DIRECTIONS = {'EE': '동향', 'WW': '서향', 'SS': '남향', 'NN': '북향',
              'ES': '남동향', 'WS': '남서향', 'EN': '북동향', 'WN': '북서향',
              'SE': '남동향', 'SW': '남서향', 'NE': '북동향', 'NW': '북서향'}


class FinLandError(RuntimeError):
    pass


class AccessDenied(FinLandError):
    pass


def manwon(value):
    if value is None:
        return ''
    amount = Decimal(str(value)) / Decimal(10000)
    if not amount.is_finite():
        raise FinLandError('유효하지 않은 가격')
    return format(amount, 'f').rstrip('0').rstrip('.') if amount % 1 else str(int(amount))


def legacy_article(article, group=None):
    """알 수 없는 인증/업소 식별자는 추정하지 않고 빈 값으로 남긴다."""
    if not isinstance(article, dict) or not article.get('articleNumber'):
        raise FinLandError('새 API 매물번호 누락')
    trade = article.get('tradeType')
    if trade not in TRADES:
        raise FinLandError(f'지원하지 않는 거래 유형: {trade}')
    price = article.get('priceInfo') or {}
    amount = price.get('dealPrice' if trade == 'A1' else 'warrantyPrice')
    if amount is None:
        raise FinLandError(f"가격 누락: {article['articleNumber']}")
    space = article.get('spaceInfo') or {}
    detail = article.get('articleDetail') or {}
    broker = article.get('brokerInfo') or {}
    verify = article.get('verificationInfo') or {}
    media = article.get('articleMedia') or {}
    coords = (article.get('address') or {}).get('coordinates') or {}
    raw = {
        'articleNo': str(article['articleNumber']), 'tradeTypeName': TRADES[trade],
        'tradeTypeCode': trade, 'buildingName': article.get('dongName') or '',
        'floorInfo': detail.get('floorInfo') or '',
        'area1': space.get('supplySpace', ''), 'area2': space.get('exclusiveSpace', ''),
        'dealOrWarrantPrc': manwon(amount), 'rentPrc': manwon(price.get('rentPrice')),
        'direction': DIRECTIONS.get(detail.get('direction'), detail.get('direction') or ''),
        'articleFeatureDesc': detail.get('articleFeatureDescription') or '',
        'realtorName': broker.get('brokerageName') or '',
        'realtorId': broker.get('realtorId') or '',
        'cpName': broker.get('cpName') or broker.get('brokerName') or broker.get('cpId') or '',
        'articleConfirmYmd': (verify.get('articleConfirmDate') or '').replace('-', ''),
        'verificationTypeCode': verify.get('verificationType') or '',
        'photoCount': media.get('imageCount') or 0,
        'longitude': coords.get('xCoordinate', ''), 'latitude': coords.get('yCoordinate', ''),
        'priceChangeState': {1: 'UP', -1: 'DOWN'}.get(price.get('priceChangeStatus'), ''),
        '_fin_source': article,
    }
    if group:
        count = (group.get('realtorCount') or 0) + (group.get('directTradeCount') or 0)
        raw['sameAddrCnt'] = count
        ranges = (group.get('representativePriceInfo') or {}).get('dealPrice' if trade == 'A1' else 'warrantyPrice') or {}
        raw['sameAddrMinPrc'] = manwon(ranges.get('minPrice'))
        raw['sameAddrMaxPrc'] = manwon(ranges.get('maxPrice'))
    return raw


def unpack_page(payload):
    if not isinstance(payload, dict) or payload.get('isSuccess') is not True:
        code = payload.get('detailCode', '잘못된 응답') if isinstance(payload, dict) else '잘못된 응답'
        if code == 'TOO_MANY_REQUESTS':
            raise AccessDenied('네이버 요청 제한: TOO_MANY_REQUESTS. 추가 요청 없이 중단합니다.')
        raise FinLandError(f'네이버 API 실패: {code}')
    result = payload.get('result')
    if (not isinstance(result, dict) or not isinstance(result.get('list'), list)
            or type(result.get('hasNextPage')) is not bool):
        raise FinLandError('새 API 목록/페이지네이션 응답 형식 변경')
    articles = []
    for item in result['list']:
        if not isinstance(item, dict):
            raise FinLandError('새 API 목록에 빈 매물 항목')
        representative = item.get('representativeArticleInfo')
        if not isinstance(representative, dict):
            raise FinLandError('대표 매물 정보 누락')
        group = item.get('duplicatedArticleInfo') or {}
        children = group.get('articleInfoList') or []
        if not isinstance(children, list):
            raise FinLandError('동일매물 광고 목록 형식 변경')
        members = {str(representative.get('articleNumber')): representative}
        for child in children:
            if not isinstance(child, dict) or not child.get('articleNumber'):
                raise FinLandError('동일매물 광고 상세 누락')
            members[str(child['articleNumber'])] = child
        expected = (group.get('realtorCount') or 0) + (group.get('directTradeCount') or 0)
        if expected > len(members):
            raise FinLandError(f'동일매물 광고 누락: {len(members)}/{expected}. 대표 광고만으로 시트를 교체하지 않습니다.')
        for member in members.values():
            articles.append(legacy_article(member, group))
    return result, articles


async def collect_pages(fetch, complex_id, complex_name, *, max_pages=300):
    body = {'complexNumber': str(complex_id), 'size': 100, 'tradeTypes': [],
            'pyeongTypes': [], 'dongNumbers': [], 'userChannelType': 'PC',
            'articleSortType': 'RANKING_DESC', 'lastInfo': []}
    seen_cursors, seen_groups, properties = set(), set(), {}
    total = None
    for page_no in range(1, max_pages + 1):
        result, articles = unpack_page(await fetch(dict(body)))
        count = result.get('totalCount')
        if not isinstance(count, int) or count < 0:
            raise FinLandError('전체 매물 수 누락')
        if total is None:
            total = count
        elif total != count:
            raise FinLandError('수집 도중 전체 매물 수 변경: 다시 실행이 필요합니다.')
        before = len(seen_groups)
        for item in result['list']:
            seen_groups.add(str(item['representativeArticleInfo']['articleNumber']))
        for raw in articles:
            properties[raw['articleNo']] = {
                'complex_id': str(complex_id), 'complex_name': complex_name,
                'article_no': raw['articleNo'], 'raw_data': raw,
                'is_owner_flag': raw['verificationTypeCode'] == 'OWNER',
                'extracted_at': datetime.now().isoformat(), 'page_number': str(page_no),
            }
        if not result['hasNextPage']:
            if len(seen_groups) != total:
                raise FinLandError(f'단지 목록 누락: 대표 매물 {len(seen_groups)}/{total}')
            return list(properties.values())
        cursor = result.get('lastInfo')
        key = json.dumps(cursor, ensure_ascii=False, sort_keys=True)
        if not isinstance(cursor, list) or not cursor or key in seen_cursors or before == len(seen_groups):
            raise FinLandError('목록 커서 정체 또는 누락: 일부 데이터로 시트를 교체하지 않습니다.')
        seen_cursors.add(key)
        body['lastInfo'] = cursor
        if not result.get('seed'):
            raise FinLandError('다음 페이지 정렬 seed 누락')
        body['seed'] = result['seed']
    raise FinLandError(f'단지 페이지 상한 {max_pages} 초과')


class FinLandSession:
    """전체 단지를 하나의 일반 브라우저 세션으로 읽는다."""
    def __init__(self, channel=None):
        self.channel = channel
        self.playwright = self.browser = self.context = None
        self.denied = None
        self.last_request = 0
        self.brokers = {}
        self.sheet_write_started = False

    async def __aenter__(self):
        try:
            self.playwright = await async_playwright().start()
            options = {'headless': True}
            if self.channel:
                options['channel'] = self.channel
            self.browser = await self.playwright.chromium.launch(**options)
            self.context = await self.browser.new_context(locale='ko-KR')
            page = await self.context.new_page()
            def observe(response):
                if response.url.startswith(BASE + '/front-api/') and response.status in (403, 429):
                    self.denied = f'네이버 HTTP {response.status}: {response.url.split("?")[0]}'
            page.on('response', observe)
            response = await page.goto(BASE + '/', wait_until='domcontentloaded', timeout=60000)
            if response and response.status in (403, 429):
                self.denied = f'네이버 HTTP {response.status}'
            await page.wait_for_timeout(2500)
            if self.denied:
                raise AccessDenied(self.denied)
            return self
        except BaseException:
            await self.__aexit__(None, None, None)
            raise

    async def __aexit__(self, *args):
        try:
            if self.browser:
                await self.browser.close()
        finally:
            if self.playwright:
                await self.playwright.stop()

    async def fetch(self, body):
        if self.denied:
            raise AccessDenied(self.denied)
        # 요청을 순차 처리하고 거절된 요청은 다시 보내지 않는다.
        loop = asyncio.get_running_loop()
        await asyncio.sleep(max(0, self.last_request + 1.1 - loop.time()))
        self.last_request = loop.time()
        response = await self.context.request.post(BASE + LIST_PATH, data=body, timeout=30000)
        if response.status in (403, 429):
            self.denied = f'네이버 HTTP {response.status}: {LIST_PATH}'
            raise AccessDenied(self.denied)
        if not response.ok:
            raise FinLandError(f'새 목록 API HTTP {response.status}')
        payload = await response.json()
        if isinstance(payload, dict) and payload.get('detailCode') == 'TOO_MANY_REQUESTS':
            self.denied = '네이버 요청 제한: TOO_MANY_REQUESTS'
            raise AccessDenied(self.denied)
        return payload

    async def collect(self, complex_id, complex_name, collect_brokers=False):
        properties = await collect_pages(self.fetch, complex_id, complex_name)
        if collect_brokers:
            for prop in properties:
                raw = prop['raw_data']
                # 기존 코드처럼 업소별 대표 광고 한 건만 보조 조회한다.
                key = raw['realtorId'] or (raw['realtorName'], raw['cpName'])
                if key not in self.brokers:
                    await asyncio.sleep(1.1)
                    response = await self.context.request.get(
                        BASE + '/front-api/v1/article/agent',
                        params={'articleNumber': raw['articleNo']}, timeout=30000)
                    if response.status in (403, 429):
                        self.denied = f'네이버 중개업소 API HTTP {response.status}'
                        raise AccessDenied(self.denied)
                    if not response.ok:
                        raise FinLandError(f'중개업소 API HTTP {response.status}')
                    data = await response.json()
                    if data.get('isSuccess') is not True or not isinstance(data.get('result'), dict):
                        raise FinLandError('중개업소 응답 실패 또는 형식 변경')
                    agent = data['result']
                    phone = agent.get('phone') or {}
                    self.brokers[key] = {
                        'id': agent.get('realtorId') or '',
                        'name': agent.get('brokerageName') or raw['realtorName'],
                        'address': agent.get('address') or '',
                        'office_phone': phone.get('brokerage') or '',
                        'mobile_phone': phone.get('mobile') or '',
                    }
                prop['broker_detail'] = self.brokers[key]
        return properties
