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

    def test_sheet_layout_moves_group_columns_and_drops_price_change(self):
        headers = [
            "단지명", "거래구분", "동", "층수", "면적", "가격", "가격변동", "중복업소",
            "중개업소", "중개업소ID", "등록일자", "방향", "특기사항", "제공", "집주인",
            "직거래", "사진 유무", "경도", "위도", "매물번호", "인증광고",
            "묶음가격", "묶음내역",
        ]
        out = mg.to_sheet_layout(headers)
        self.assertEqual(
            out[:10],
            ["단지명", "거래구분", "동", "층수", "면적", "가격", "중복업소",
             "묶음가격", "묶음내역", "중개업소"],
        )
        self.assertNotIn("가격변동", out)
        self.assertEqual(out[-1], "인증광고")
        self.assertEqual(len(out), 22)
        self.assertEqual(mg.SHEET_COL_중개업소, 9)
        # 묶음 열이 없는 21열 줄도 같은 22열로 맞춰진다
        self.assertEqual(len(mg.to_sheet_layout(headers[:21])), 22)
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


if __name__ == "__main__":
    unittest.main()
