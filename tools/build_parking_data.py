#!/usr/bin/env python3
# NOTE(v3.11): 이 스크립트는 천안 CSV 55행 기준본만 만듭니다. 지금 배포본(82행)은
#   tools/build_parking_union.py 로 재생성하세요. (이 파일을 그대로 실행하면 아산·운영자 확인분이 빠집니다.)
# -*- coding: utf-8 -*-
"""Build normalized parking data from the official Cheonan City Corporation CSV."""
from __future__ import annotations
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/source/cheonan-city-corporation-parking-20250716.csv"
OUTPUT = ROOT / "data/parking_cheonansi.json"
SOURCE_URL = "https://www.data.go.kr/data/15110970/fileData.do"
SOURCE_DATE = "2025-07-16"


def number(value: str | None) -> int:
    value = (value or "").strip().replace(",", "")
    if not value:
        return 0
    match = re.search(r"-?\d+", value)
    return int(match.group(0)) if match else 0


def main() -> int:
    raw = SOURCE.read_bytes()
    text = raw.decode("euc_kr")
    reader = csv.DictReader(text.splitlines())
    rows = list(reader)
    required = ["구분", "주차장명", "주소", "총면수", "장애인전용", "임산부용", "경차전용", "전기차충전", "사용제한", "위도", "경도"]
    if reader.fieldnames != required:
        raise SystemExit(f"Unexpected source columns: {reader.fieldnames!r}")

    items = []
    invalid_coordinates = []
    for index, row in enumerate(rows, 1):
        try:
            lat, lng = float(row["위도"].strip()), float(row["경도"].strip())
        except (TypeError, ValueError):
            invalid_coordinates.append(index)
            continue
        if not (33 <= lat <= 39 and 124 <= lng <= 132):
            invalid_coordinates.append(index)
            continue
        items.append({
            "id": f"cheon-an-{index:03d}",
            "name": row["주차장명"].strip(),
            "priceType": row["구분"].strip(),
            "address": row["주소"].strip(),
            "totalSpaces": number(row["총면수"]),
            "accessibleSpaces": number(row["장애인전용"]),
            "pregnantSpaces": number(row["임산부용"]),
            "compactSpaces": number(row["경차전용"]),
            "evSpaces": number(row["전기차충전"]),
            "restrictions": row["사용제한"].strip(),
            "lat": lat,
            "lng": lng,
            "dataDate": SOURCE_DATE,
        })

    if invalid_coordinates:
        raise SystemExit(f"Rows without valid coordinates: {invalid_coordinates}")

    prices = Counter(item["priceType"] for item in items)
    summary = {
        "rowCount": len(items),
        "paidCount": prices.get("유료", 0),
        "freeCount": prices.get("무료", 0),
        "totalSpaces": sum(item["totalSpaces"] for item in items),
        "accessibleSpaces": sum(item["accessibleSpaces"] for item in items),
        "pregnantSpaces": sum(item["pregnantSpaces"] for item in items),
        "compactSpaces": sum(item["compactSpaces"] for item in items),
        "evSpaces": sum(item["evSpaces"] for item in items),
        "restrictedFacilities": sum(bool(item["restrictions"] and item["restrictions"] not in ("0", "없음", "해당없음")) for item in items),
        "coordinatesValid": len(items),
    }
    payload = {
        "meta": {
            "sourceTitle": "천안도시공사_주차장 현황",
            "sourceUrl": SOURCE_URL,
            "sourceDate": SOURCE_DATE,
            "sourceUpdateCycle": "연간",
            "sourceNextExpectedDate": "2026-07-20",
            "sourceSha256": hashlib.sha256(raw).hexdigest(),
            "sourceEncoding": "EUC-KR",
            "coverage": "천안도시공사 공개 파일에 수록된 천안시 관리 주차장만 포함; 아산시·민간 전체 목록은 포함하지 않음",
            "pageNarrativeClaims": {
                "facilities": 54,
                "paidFacilities": 12,
                "freeFacilities": 42,
                "totalSpaces": 3586,
                "accessibleSpaces": 170,
                "compactSpaces": 59,
                "evSpaces": 10,
            },
            "csvSummary": summary,
            "limitations": [
                "공공데이터 설명문과 다운로드 CSV의 행 수·일부 합계가 달라 지도는 CSV 원본 값을 기준으로 함.",
                "CSV에는 운영시간과 세부 요금표가 없어 해당 항목은 제공하지 않음.",
                "CSV의 전기차 값은 전기차 구획 수이며 충전기 타입·운영사·출력·실시간 상태가 아님.",
                "아산시 주차시설과 민간 전체 시설은 이 파일에 포함되지 않음.",
            ],
        },
        "items": items,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
