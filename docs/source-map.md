# 어느 파일을 열어야 할까

[처음으로](../README.md) · [시험 실행](runbook.md)

## 현재 쓰는 구조와 공개본

|질문|파일|확인할 함수와 조건|
|---|---|---|
|무엇을 저장할 수 있나?|[cm.py](../rollout/cm.py)|check, parse, guard_external. 정규화와 길이, 긴 숫자와 금칙어, 제목과 요약의 조합|
|왜 검색이 막혔나?|[topic.py](../rollout/topic.py)|privacy, plan. 다른 범위의 이름이 섞였는지, 제목 후보가 잘렸는지 검사|
|왜 직전 기록을 먼저 읽나?|[topic.py](../rollout/topic.py)|validate, process. 이전 ID부터 최신 후보까지 연결|
|대화로 검수 승인을 만들 수 있나?|[review_event.py](../rollout/review_event.py)|version, event, prepare. 검수와 사용자 판단, 반영 SHA를 각각 검사|
|시험 PR 원문은 어디에 있나?|[sample_review.py](../rollout/sample_review.py)|공개본은 요청·결과 JSON을 합성한다. 실제 원문은 넣지 않는다.|
|같은 요청을 두 번 실행하면?|[검수 시험](../rollout/test_review_event.py) · [이력 시험](../rollout/test_topic.py)|중복, 다른 검수 출처, 철회, 병합, 수신 경계, 320회 정정|
|파일 접근에 실패하면?|[CLI 시험](../rollout/test_topic_cli.py) · [검색 시험](../rollout/test_lookup.py)|DB 부재, 별도 임시 경로, 읽기 전용, 이름의 모호함|
|이전 페이지와 어떻게 달라졌나?|[개인 영역 시험](../rollout/test_personal.py) · [기본 시험](../rollout/test_cm.py)|개인과 공용의 구분, 구형 CM2의 동기화와 복구|
|어디서 측정했나?|[부하](../rollout/scale_lab.py) · [순서](../rollout/scale_replay.py) · [별칭](../rollout/scale_cases.py)|합성 데이터 생성부터 기대값 대조까지|
|화면의 근거는?|[일곱 단계](../tools/replay.py) · [브라우저 시험](../tools/test_browser.py)|실행 결과와 표시할 상태 대조, 양쪽 화면에서 조작 확인|

## 초기 실험 코드

이 디렉터리는 현행 공유 DB와 독립적이다. CLI를 여는 코드는 당시의 macOS와 설치 위치에 의존한다. 전용 임시 경로와 모의 입력을 사용해야 한다.

|경로|실험 목적과 제한|
|---|---|
|[memory](../lab/memory.py) · [session](../lab/session.py)|제한된 문장과 질문을 분리한다. stage, commit, recover 뒤 새 세션에서 필요한 사실만 복원한다.|
|[backup](../lab/backup.py) · [기본 시험](../lab/tests/test_memory.py)|암호화 스냅숏, 삭제 원장, 새 대상에만 복구, 실패와 순서 역전, 직접 발화와 외부 출처의 차이|
|[server](../lab/server.py) · [bridge](../lab/bridge.py)|stdio MCP 한 번에 읽기, 변경 이력, 쓰기 중 한 가지 범위를 지정한다. 쓰기 도구에는 이미 검증한 사건만 넘긴다.|
|[direct](../lab/direct.py) · [직접 기록 시험](../lab/tests/test_direct.py)|발화자의 근거와 기대한 버전을 검사한다. 맞지 않는 내용이나 뒤늦은 정정을 거부한다.|
|[직접 실행](../lab/direct_trial.py) · [여러 항목](../lab/direct_multi.py) · [재검사](../lab/direct_recheck.py)|참여 모델의 선별과 저장, 상대의 회수, 같은 발화에서 여러 후보를 선택하는 문제|
|[구조화 응답](../lab/structured_trial.py)|호스트가 답변과 기억 배열을 분리하는 경우. MCP가 없는 비교 경로|
|[자연어](../lab/natural.py) · [세션](../lab/natural_session.py) · [이벤트](../lab/native_trial.py)|로컬 모델로 다시 읽은 비교 실험. 기본 저장 경로에서 사용하지 않는다.|
|[Codex hook](../lab/probe_codex.py) · [알림](../lab/probe_notify.py) · [pilot](../lab/pilot.py)|임시 입력 표식, notify, 가상 전시 규칙. 운영 설정 파일은 포함하지 않았다.|
|[시작 순서](../lab/test_order.py) · [승인 의미](../lab/test_meaning.py) · [검색](../lab/benchmark.py)|CLI 순서를 뒤집은 경우, 제안·결정·승인 구분, 17개 검색 질문|

## 초기 엔진의 구현 단위

1. queue는 직접 발화 이벤트를 먼저 남긴다. 재전달에는 같은 처리 결과를 쓴다. 내용이 같으면 버전 대신 최종 확인 시각과 감사 기록을 갱신한다.
2. facts는 키, 버전, 값과 의미, 직접 발화·복구의 출처, agent와 이벤트 ID, 유효 시점, 생성과 최종 확인 시각, 복구 원본을 구분한다. 늦은 과거 입력은 stale, 같은 시점의 모순과 기대 버전 경합은 conflict다.
3. 일반 조회는 최대 세 주제에서 최신판부터 가져온다. 과거판은 이력 질문에만 포함한다. JSON 길이 상한은 3,000자다. 잘림을 명시한다.
4. 의향, 결정, 승인, 본인의 진행 보고와 실제 관측을 구별한다. 증거 파일의 버전과 값이 일치할 때만 별도 관측 근거를 남긴다. 과거 버전의 증거는 새 버전으로 옮기지 않는다.
5. 과거 실험에서 프로세스 4개가 같은 내용 32건을 처리했을 때 실제 내용 버전은 하나였다. 강제 종료 후 재생은 시험용 프로세스에서만 수행했다. 웹, 문서, 메일, 도구, AI 발화에서 같은 문장을 주어도 직접 발화로 기록하지 않았다.

## 공개하지 않은 부분과 이유

실제 대화 원문, 운영 DB와 백업, 개인용 규칙의 고유 명칭, Notion 및 GitHub의 비공개 식별자, 일회성 설치·복구 스크립트와 실제 앱의 화면은 공개하지 않는다. 데이터를 가져오는 절차와 제외 기준은 [이전 기록](decisions.md)에 남겼다. 과거 운영판을 설치하는 패키지나 무인 동기화 서비스로 사용하지 않는다. 실험 자료는 재현 가능한 합성 코드와 새로 실행한 로그로 대체했다.
