"""매일 전일 종가 (2026-12-09 사용자 요청: "종가라도 조회되게").

점수는 주 1회 그대로 두고, 화면에서 볼 종가만 매 거래일 아침에 가볍게 갱신한다.
- KRX 일별매매(코스피·코스닥)에서 가장 최근 거래일 하루치만 받는다 (KRX는 다음 날 아침에 공개).
- 결과는 site/prices.json 하나: {"date", "updated", "p": {종목코드: [이름, 종가, 전일 대비, 등락률(%), 시장, 시총(억)]}}
- 데이터 저장소(Release)는 건드리지 않는다. 실행 1분 안팎.
실행: python -m qs.prices
"""
from __future__ import annotations

import datetime as dt
import json

from .collect.krx import KRX
from .util import ROOT, log, today_kst

APIS = (("sto/stk_bydd_trd", "KOSPI"), ("sto/ksq_bydd_trd", "KOSDAQ"))
OUT = ROOT / "site" / "prices.json"


def _num(v):
    try:
        return float(str(v).replace(",", "")) if v not in (None, "", "-") else None
    except ValueError:
        return None


def build(rows_by_market: dict[str, list[dict]], day: str) -> dict:
    p = {}
    for mk, rows in rows_by_market.items():
        for r in rows:
            c, close = r.get("ISU_CD"), _num(r.get("TDD_CLSPRC"))
            if not c or not close:
                continue
            mc = _num(r.get("MKTCAP"))
            p[c] = [r.get("ISU_NM"), close, _num(r.get("CMPPREVDD_PRC")), _num(r.get("FLUC_RT")), mk,
                    round(mc / 1e8) if mc else None]                     # 시가총액(억) — 검색 결과 정렬용
    return {"date": day, "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "source": "KRX 일별매매정보 (전 거래일 종가, 다음 날 아침 공개)", "p": p}


def latest(k: KRX, start: dt.date, back: int = 10) -> tuple[str, dict[str, list[dict]]] | None:
    """start부터 거꾸로 코스피 시세가 있는 첫 날을 찾는다 (오늘 자료는 아직 없음 → 어제부터)."""
    d = start
    for _ in range(back):
        if d.weekday() < 5:
            bd = d.strftime("%Y%m%d")
            kospi = k.fetch(APIS[0][0], bd)
            if kospi:
                return bd, {"KOSPI": kospi, "KOSDAQ": k.fetch(APIS[1][0], bd)}
        d -= dt.timedelta(days=1)
    return None


def run() -> dict:
    k = KRX(budget=40)
    if not k.key:
        raise SystemExit("KRX_API_KEY 없음")
    got = latest(k, today_kst() - dt.timedelta(days=1))
    if not got:
        raise SystemExit("최근 10일 안에 시세 없음")
    day, rows = got
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        if old.get("date", "") > day:                       # 더 새 자료를 옛 자료로 덮지 않음
            log(f"시세: 기존 {old['date']}가 더 최신 → 유지")
            return {"date": old["date"], "kept": True}
    res = build(rows, day)
    OUT.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"시세: {day} 종가 {len(res['p'])}종목")
    return {"date": day, "n": len(res["p"])}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
