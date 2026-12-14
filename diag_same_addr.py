#!/usr/bin/env python3
"""진단용: 한 단지의 매물 목록 원본 응답을 그대로 저장한다(시트는 건드리지 않음)."""
import asyncio
import json
import os
import re

import main_github


async def main():
    complex_id = os.getenv("DIAG_COMPLEX_ID", "502")
    complex_name = os.getenv("DIAG_COMPLEX_NAME", "한양8차")
    crawler = main_github.AggressiveCardScroll(
        complex_id, complex_name, collect_broker_details=False
    )
    result = await crawler.run()
    urls = []
    for item in crawler.api_responses:
        # 요청 주소에서 조건값만 남긴다
        urls.append(re.sub(r"^https?://[^/]+", "", item.get("url", "")))
    out = {
        "complex_id": complex_id,
        "complex_name": complex_name,
        "property_count": result.get("property_count"),
        "error": result.get("error"),
        "request_urls": urls,
        "response_top_keys": sorted(
            {k for item in crawler.api_responses for k in (item.get("data") or {}).keys()}
        ),
        "articles": [p.get("raw_data", {}) for p in crawler.property_cards],
    }
    with open("diag_same_addr.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"articles: {len(out['articles'])}")


if __name__ == "__main__":
    asyncio.run(main())
