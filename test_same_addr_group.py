"""네이버 동일매물 묶음(sameAddr*) 통합 로직 테스트."""
import unittest

import main_github as mg


def _row(no, floor, area, price, broker):
    row = [""] * 21
    row[mg.COL_단지명] = "한양8차"
    row[mg.COL_거래구분] = "매매"
    row[mg.COL_동] = "81동"
    row[mg.COL_층수] = floor
    row[mg.COL_면적] = area
    row[mg.COL_가격] = price
    row[mg.COL_중개업소] = broker
    row[mg.COL_매물번호] = no
    return row


ALIAS = {"byName": {}, "byId": {}}


class ListingContainerWaitTest(unittest.TestCase):
    """목록이 안 뜰 때 원인(HTTP 상태·주소·제목·화면 글자)을 기록하는지 확인한다."""

    class _Page:
        url = "https://example.test/blocked"

        def __init__(self, found):
            self.found = found

        async def wait_for_selector(self, *args, **kwargs):
            if not self.found:
                raise TimeoutError("없음")

        async def title(self):
            return "안내"

        async def evaluate(self, script):
            return "잠시 후 다시"

    def _run(self, found):
        import asyncio
        from unittest import mock
        crawler = mg.AggressiveCardScroll("1", "시험")
        crawler.page = self._Page(found)
        crawler.last_status = 429
        with mock.patch.object(mg, "debug_log") as log:
            result = asyncio.run(crawler.wait_for_listing_container(timeout=10))
        return result, " ".join(str(c.args[0]) for c in log.call_args_list)

    def test_container_found(self):
        self.assertEqual(self._run(True), (True, ""))

    def test_missing_container_logs_page_state(self):
        found, message = self._run(False)
        self.assertFalse(found)
        for part in ("HTTP 429", "example.test/blocked", "안내", "잠시 후 다시"):
            self.assertIn(part, message)


class SameAddrGroupTest(unittest.TestCase):
    def test_naver_group_merges_different_floor_and_price(self):
        info = {
            "1": {"count": 3, "min": "79억 6,000", "max": "85억"},
            "2": {"count": 3, "min": "79억 6,000", "max": "85억"},
            "3": {"count": 3, "min": "79억 6,000", "max": "85억"},
        }
        rows = [
            _row("1", "고/15", "218/204m²", "79억 6,000", "솔로몬"),
            _row("2", "13/15", "218/204m²", "85억", "삼호"),
            _row("3", "고/15", "218/204m²", "85억", "고려"),
            # 묶음 밖 광고: 층·가격 글자가 같아도 다른 면적이면 묶음에 끼지 않는다
            _row("4", "13/15", "224/210m²", "85억", "형제"),
        ]
        result = mg.process_duplicate_listings(rows, ALIAS, info)["finalDataRows"]
        self.assertEqual(len(result), 2)
        group = result[0]
        self.assertEqual(group[mg.COL_중복업소수], 3)
        self.assertEqual(group[mg.COL_층수], "13/15")
        self.assertEqual(group[mg.COL_가격], "79억 6,000")
        self.assertEqual(group[mg.COL_묶음가격], "79.6~85")
        self.assertEqual(group[mg.COL_묶음내역], "79.6 솔로몬 / 85 삼호, 고려")
        self.assertEqual(result[1][mg.COL_중개업소], "형제")
        self.assertEqual(result[1][mg.COL_묶음가격], "")

    def test_owner_verified_price_and_broker_are_recorded(self):
        info = {str(n): {"count": 4, "min": "55억", "max": "65억"} for n in range(1, 5)}
        rows = [
            _row("1", "9/14", "156/144m²", "55억", "반포"),
            _row("2", "9/14", "156/144m²", "55억", "케빈"),
            _row("3", "9/14", "156/144m²", "59억", "딥블루"),
            _row("4", "9/14", "156/144m²", "65억", "아산"),
        ]
        rows[0][mg.COL_집주인] = "집주인"
        rows[2][mg.COL_집주인] = "집주인"
        row = mg.process_duplicate_listings(rows, ALIAS, info)["finalDataRows"][0]
        self.assertEqual(row[mg.COL_인증가격], "55")
        self.assertEqual(row[mg.COL_인증업소], "55 반포 / 59 딥블루")

    def test_cheapest_price_is_not_verified_when_only_higher_ad_is(self):
        info = {str(n): {"count": 2, "min": "77억", "max": "90억"} for n in (1, 2)}
        rows = [
            _row("1", "7/13", "202/183m²", "77억", "야베스"),
            _row("2", "7/13", "202/183m²", "90억", "수달"),
        ]
        rows[1][mg.COL_집주인] = "집주인"
        row = mg.process_duplicate_listings(rows, ALIAS, info)["finalDataRows"][0]
        self.assertEqual(row[mg.COL_가격], "77억")
        self.assertEqual(row[mg.COL_인증가격], "90")
        self.assertEqual(row[mg.COL_인증업소], "수달")

    def test_unverified_and_single_ads(self):
        rows = [
            _row("1", "5/14", "163/153m²", "53억 8,000", "하나"),
            _row("2", "고/14", "163/153m²", "60억", "구정"),
        ]
        rows[0][mg.COL_집주인] = "집주인"
        out = mg.process_duplicate_listings(rows, ALIAS, {})["finalDataRows"]
        self.assertEqual((out[0][mg.COL_인증가격], out[0][mg.COL_인증업소]), ("53.8", "하나"))
        self.assertEqual((out[1][mg.COL_인증가격], out[1][mg.COL_인증업소]), ("", ""))

    def test_same_price_group_has_no_range(self):
        info = {
            "1": {"count": 2, "min": "100억", "max": "100억"},
            "2": {"count": 2, "min": "100억", "max": "100억"},
        }
        rows = [
            _row("1", "고/15", "224/210m²", "100억", "청담스타"),
            _row("2", "고/15", "224/210m²", "100억", "압구정강남"),
        ]
        result = mg.process_duplicate_listings(rows, ALIAS, info)["finalDataRows"]
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][mg.COL_중복업소수], 2)
        self.assertEqual(result[0][mg.COL_묶음가격], "")

    def test_ambiguous_signature_is_not_merged(self):
        # 서명이 같은 광고가 네이버 광고 수보다 많으면 서로 다른 호수가 겹친 것 → 묶지 않음
        info = {str(i): {"count": 2, "min": "50억", "max": "52억"} for i in range(1, 5)}
        rows = [
            _row("1", "고/15", "218/204m²", "50억", "가"),
            _row("2", "고/15", "218/204m²", "52억", "나"),
            _row("3", "저/15", "218/204m²", "50억", "다"),
            _row("4", "저/15", "218/204m²", "52억", "라"),
        ]
        result = mg.process_duplicate_listings(rows, ALIAS, info)["finalDataRows"]
        self.assertEqual(len(result), 4)

    def test_without_info_keeps_previous_behaviour(self):
        rows = [
            _row("1", "고/15", "218/204m²", "85억", "가"),
            _row("2", "고/15", "218/204m²", "85억", "나"),
            _row("3", "고/15", "218/204m²", "86억", "다"),
        ]
        result = mg.process_duplicate_listings(rows, ALIAS, {})["finalDataRows"]
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0][mg.COL_중복업소수], 2)

    def test_sheet_layout_matches_agreed_column_order(self):
        headers = [
            "단지명", "거래구분", "동", "층수", "면적", "가격", "가격변동", "중복업소",
            "중개업소", "중개업소ID", "등록일자", "방향", "특기사항", "제공", "집주인",
            "직거래", "사진 유무", "경도", "위도", "매물번호", "인증광고",
            "묶음가격", "묶음내역", "인증가격", "인증업소",
        ]
        out = mg.to_sheet_layout(headers)
        self.assertEqual(out, [
            "단지명", "거래구분", "동", "층수", "면적", "가격", "묶음가격", "묶음내역",
            "인증가격", "인증업소", "중개업소", "등록일자", "중복업소", "방향", "특기사항", "제공", "집주인",
            "직거래", "사진 유무", "경도", "위도", "매물번호", "인증광고", "중개업소ID",
        ])
        self.assertNotIn("가격변동", out)
        # 묶음 열이 없는 21열 줄도 같은 24열로 맞춰진다
        self.assertEqual(len(mg.to_sheet_layout(headers[:21])), 24)

    def test_price_is_written_in_eok(self):
        self.assertEqual(mg.format_price_eok("36억 9,000"), "36.9")
        self.assertEqual(mg.format_price_eok("45억"), "45")
        self.assertEqual(mg.format_price_eok("36억 9,500"), "36.95")
        self.assertEqual(mg.format_price_eok("9,000"), "0.9")
        self.assertEqual(mg.format_price_eok("1억/360만원"), "1억/360만원")
        sale = _row("1", "고/15", "218/204m²", "36억 9,000", "가")
        self.assertEqual(mg.format_row_for_sheet(sale)[5], "36.9")
        rent = _row("2", "고/15", "218/204m²", "1억/360만원", "가")
        rent[mg.COL_거래구분] = "월세"
        self.assertEqual(mg.format_row_for_sheet(rent)[5], "1억/360만원")

    def test_display_name_comes_from_second_broker_tab(self):
        display = mg.build_display_alias([
            ["ID", "중개업소명", "실제상호", "주소", "사무실번호", "휴대전화", "구분"],
            ["n5458844", "(주)야베스부동산중개법인", "신-야베스", "", "", "", "압구정업소"],
            ["m5454321", "", "한-고려", "", "", "", "압구정업소"],
        ])
        alias = {
            "byName": {mg.broker_name_key("(주)솔로몬부동산중개법인"): "(주)야베스부동산중개법인"},
            "byId": {},
            "display": display,
        }
        # 이름으로 직접
        self.assertEqual(
            mg.resolve_broker_display_name(alias, "(주)야베스부동산중개법인", ""), "신-야베스")
        # ID로
        self.assertEqual(
            mg.resolve_broker_display_name(alias, "압구정고려공인중개사사무소", "m5454321"), "한-고려")
        # 기존 탭 매핑을 거쳐 '2' 탭 이름으로
        self.assertEqual(
            mg.resolve_broker_display_name(alias, "(주)솔로몬부동산중개법인", "y5181900"), "신-야베스")
        # 어디에도 없으면 원래 이름
        self.assertEqual(
            mg.resolve_broker_display_name(alias, "처음보는공인중개사사무소", "x1"), "처음보는공인중개사사무소")
        rows = [
            _row("1", "고/15", "218/204m²", "85억", "(주)야베스부동산중개법인"),
            _row("2", "고/15", "218/204m²", "85억", "(주)솔로몬부동산중개법인"),
        ]
        result = mg.process_duplicate_listings(rows, alias, {})
        self.assertEqual(result["finalDataRows"][0][mg.COL_중개업소], "신-야베스")
        self.assertEqual(result["finalDataRows"][0][mg.COL_중복업소수], 1)
        self.assertFalse(result["finalDataInfos"][0]["묶음"])

    def test_broker_order_is_purple_green_normal_red(self):
        owner = {"초록": True, "보라": True}
        valid = {"초록", "일반"}
        counts = {"초록": 10, "일반": 10, "보라": 1, "빨강": 1}
        ordered = mg.order_and_color_brokers(["빨강", "일반", "초록", "보라"], owner, valid, counts)
        self.assertEqual([n for n, _ in ordered], ["보라", "초록", "일반", "빨강"])
        self.assertEqual(ordered[0][1], mg.COLOR_집주인_저빈도_TEXT)
        self.assertEqual(ordered[1][1], mg.COLOR_집주인_TEXT)
        self.assertIsNone(ordered[2][1])
        self.assertEqual(ordered[3][1], mg.COLOR_저빈도_TEXT)

    def test_styles_colour_group_cells_only_and_reorder_names(self):
        class _Fake:
            def __init__(self):
                self.requests = []
            def spreadsheets(self):
                return self
            def batchUpdate(self, spreadsheetId, body):
                self.requests.extend(body["requests"])
                return self
            def execute(self):
                return {}

        info = {str(i): {"count": 3, "min": "45억", "max": "46억"} for i in (1, 2, 3)}
        rows = [
            _row("1", "저/14", "112/105m²", "46억", "일반업소"),
            _row("2", "저/14", "112/105m²", "46억", "집주인업소"),
            _row("3", "저/14", "112/105m²", "45억", "빨강업소"),
        ]
        rows[1][mg.COL_집주인] = "집주인"
        rows[0][mg.COL_거래구분] = rows[1][mg.COL_거래구분] = rows[2][mg.COL_거래구분] = "전세"
        result = mg.process_duplicate_listings(rows, ALIAS, info)
        infos = result["finalDataInfos"]
        self.assertEqual(infos[0]["묶음내역항목"], [("45", ["빨강업소"]), ("46", ["일반업소", "집주인업소"])])

        fake = _Fake()
        alias = {"knownCanonNames": {"일반업소", "집주인업소"}}
        counts = {"일반업소": 10, "집주인업소": 10, "빨강업소": 1}
        mg.apply_styles_and_alignment(fake, "sid", 1, infos, 1, 23, counts, alias)

        backgrounds = [
            (r["repeatCell"]["range"]["startColumnIndex"], r["repeatCell"]["range"]["endColumnIndex"],
             r["repeatCell"]["cell"]["userEnteredFormat"].get("backgroundColor"))
            for r in fake.requests
            if "repeatCell" in r and "backgroundColor" in r["repeatCell"]["fields"]
        ]
        # 줄 전체는 전세 색, 묶음가격·묶음내역 두 칸만 노랑
        self.assertIn((0, 23, mg.COLOR_전세), backgrounds)
        self.assertIn((mg.SHEET_COL_묶음가격, mg.SHEET_COL_묶음내역 + 1, mg.COLOR_묶음), backgrounds)
        self.assertNotIn((0, 23, mg.COLOR_묶음), backgrounds)

        cells = {
            r["updateCells"]["range"]["startColumnIndex"]:
                r["updateCells"]["rows"][0]["values"][0]
            for r in fake.requests if "updateCells" in r
        }
        broker_cell = cells[mg.SHEET_COL_중개업소]
        self.assertEqual(broker_cell["userEnteredValue"]["stringValue"], "집주인업소, 일반업소, 빨강업소")
        self.assertEqual(broker_cell["textFormatRuns"][0]["format"]["foregroundColor"], mg.COLOR_집주인_TEXT)
        detail_cell = cells[mg.SHEET_COL_묶음내역]
        self.assertEqual(detail_cell["userEnteredValue"]["stringValue"], "45 빨강업소 / 46 집주인업소, 일반업소")
        colours = [run["format"]["foregroundColor"] for run in detail_cell["textFormatRuns"]]
        self.assertIn(mg.COLOR_저빈도_TEXT, colours)
        self.assertIn(mg.COLOR_집주인_TEXT, colours)
        for run in detail_cell["textFormatRuns"]:
            self.assertLess(run["startIndex"], len(detail_cell["userEnteredValue"]["stringValue"]))


if __name__ == "__main__":
    unittest.main()
