"""수치의 범위는 고정 합성문 세트와 로컬 DB 호출 한 번이다."""

import json
import statistics
import tempfile
import time
from memory import Memory

corpus = {
    "brief.format": "브리핑은 세 줄로 정리해 줘.",
    "atlas.choice": "아틀라스 색상은 파랑으로 결정했어.",
    "family.milestone": "우리 아이가 오늘 처음 걸었어.",
    "health.exercise": "이번 주 운동은 수영이야.",
    "study.rates": "금리 공부는 스왑까지 마쳤어.",
    "finance.goal": "올해 저축 목표는 여행이야.",
    "career.goal": "내 커리어 목표는 개발이야.",
    "profile.value": "나는 정확성을 중요하게 생각해.",
}
queries = [
    ("브리핑 형식이 뭐였지?", "brief.format"),
    ("아침에 어떤 식으로 받고 싶어 했지?", "brief.format"),
    ("아틀라스 색상은?", "atlas.choice"),
    ("Atlas", "atlas.choice"),
    ("가족 성장 기록", "family.milestone"),
    ("아이의 최근 변화", "family.milestone"),
    ("우리 애 첫걸음은?", "family.milestone"),
    ("운동 기록", "health.exercise"),
    ("요새 무슨 종목 해?", "health.exercise"),
    ("금리 공부 어디까지 했지?", "study.rates"),
    ("저축 목표", "finance.goal"),
    ("커리어 목표", "career.goal"),
    ("가치관", "profile.value"),
    ("아이디어", None),
    ("노동운동", None),
    ("날씨", None),
    ("아이폰", None),
]
with tempfile.TemporaryDirectory() as folder:
    m = Memory(folder)
    for k, s in corpus.items():
        assert m.commit(m.stage("fixture", s, origin="human")) == "recorded"
        assert m.head(k)
    samples = []
    cases = []
    for q, k in queries:
        for _ in range(20):
            t = time.perf_counter_ns()
            data = m.recall(q, "fixture")
            samples.append((time.perf_counter_ns() - t) / 1e6)
        cases.append(
            dict(
                question=q,
                expected=k,
                actual=data[0]["k"] if data else None,
                chars=len(json.dumps(data, ensure_ascii=False)),
            )
        )
    print(
        json.dumps(
            dict(
                cases=cases,
                n=len(samples),
                correct=sum(c["expected"] == c["actual"] for c in cases),
                p50_ms=statistics.median(samples),
                p95_ms=statistics.quantiles(samples, n=100)[94],
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
    m.close()
