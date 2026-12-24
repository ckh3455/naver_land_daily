"""서비스 계정 없이 새 API 한 단지를 끝까지 검증한다."""
import asyncio
import json
import os
from pathlib import Path

from fin_land import FinLandSession


async def main():
    summary = {'source': 'fin.land.naver.com', 'complex_id': '728',
               'published_to_sheet': False}
    try:
        async with FinLandSession(channel=os.getenv('FIN_BROWSER_CHANNEL') or None) as session:
            properties = await session.collect('728', '미성1차')
            if not properties:
                raise RuntimeError('미성1차 수집 결과 0건')
            summary.update(status='success', property_count=len(properties))
            print(json.dumps(summary, ensure_ascii=False))
    except Exception as exc:
        summary.update(status='error', error=str(exc))
        print(json.dumps(summary, ensure_ascii=False))
        raise
    finally:
        Path('fin_land_smoke.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    asyncio.run(main())
