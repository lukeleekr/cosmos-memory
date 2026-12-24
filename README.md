![Cosmos Memory · Capture, revise, recall](assets/orbits.svg)

# Cosmos Memory

**어제 한 결정을 다른 앱에서 이어갈 수 있을까?** 대화에 참여한 에이전트가 오래 쓸 사실을 고르고, 다음 에이전트는 같은 주제에서 가장 최근에 확정한 내용과 이유를 찾는다. 사람이 매번 요약문을 만들어 옮겨야 한다면 목표를 달성한 것이 아니다.

**[재생 화면 다운로드](https://github.com/lukeleekr/cosmos-memory/raw/refs/heads/main/index.html)** · [동작 원리](docs/protocol.md) · [검사기 소스](rollout/topic.py) · [실험 엔진](lab/memory.py) · [7단계 재생 결과](results/trace.json)

[index.html](index.html)을 저장한 뒤 브라우저로 열면 정정, 중복, 충돌, 철회까지 일곱 장면을 재생할 수 있다. 5년과 10년을 선택하면 조회량과 지연시간이 달라진다. GitHub의 파일 보기에서는 소스가 열린다.

## 지금 확인된 범위

|경로|관찰한 결과|
|---|---|
|Muse · Pickle · Claude Code · Codex|각자 합성 취향을 기록하고 나머지 세 앱이 회수했다. 기존 대화와 새 세션이 섞인 단기 시험이다.|
|일반 Claude 앱|독서 지침 추가 후 새 대화에서 합성 진도를 자동 기록했다. Muse의 정정도 다른 앱에서 확인했다.|
|아이폰 일반 ChatGPT|[은하수 시험](docs/iphone.md)에서 별도 저장 요청 없이 기존 행에 정정본을 연결했다. Muse와 Pickle이 회수했다. Mac도 수신기 수정 후 같은 원문을 읽었고 새 프로세스에서 재검증했다. 신규 결정의 자동 저장은 실패 사례가 있다.|
|Mac 전용 정보|기기 안에 남긴다. Notion만 연결된 앱에서는 접근하지 못한다.|

**추가 검증** · 아이폰에서 쓴 CP1 취미 기록을 Mac에서 읽었다. 8자리 ID와 `hobby`를 보존하고 최초·정정과 이유를 구분했다. 웹에서도 각 시험 대화에 지침을 한 번 준 뒤 CP1과 CM3을 각각 등록하고 정정했다. [실험 조건과 한계](docs/iphone.md)를 함께 확인한다.

**계정 지침 적용 후** · [새 대화 네 건](docs/iphone.md)에서 일반 Claude 앱의 취미를 ChatGPT 웹이 정정했고, ChatGPT 웹의 프로젝트 결정을 Claude 앱이 정정했다. 각각 저장 요청 없이 기존 조건과 변경 이유를 보존했다. 아이폰 재시험은 남아 있다.

## 찾고 싶은 내용부터 열기

|궁금한 것|기록|
|---|---|
|왜 단일 파일과 상시 수집을 포기했나?|[다섯 대안과 Claude의 반론, AtriMem 분석](docs/decisions.md)|
|정정한 뒤 어떤 값이 남나?|[필드·관계·충돌·철회 규칙](docs/protocol.md)|
|어떤 앱에서 실제로 됐나?|[시간순 실험 일지와 앱별 표](docs/field-tests.md)|
|아이폰에서 저장했다고 하는데 다른 앱이 모른다면?|[조건별 실기기 결과와 재시험](docs/iphone.md) · [기록지](docs/test-sheet.md)|
|채팅 지침을 어떻게 쓸까?|[영어 예시와 제약](docs/instructions.md)|
|PR 검수가 끝나면 승인까지 끝난 걸까?|[여덟 방향의 검수와 작성자 결정](docs/reviews.md)|
|5년, 10년 뒤에도 빠를까?|[측정치와 검색 실패 사례](docs/scale.md)|
|어디를 고치고 어떻게 되돌리나?|[소스 안내](docs/source-map.md) · [실행과 복구](docs/runbook.md) · [공유 경계](SECURITY.md)|

## 직접 확인하기

Python 3.12에서 실행했다. 아래 두 명령은 외부 계정과 네트워크를 사용하지 않는다.

```sh
python3 -B tools/replay.py
python3 -B -m unittest discover -s rollout -v
```

<details><summary><b>두 사람이 같은 초안을 다르게 고치면?</b></summary>

남색 표지를 산호색으로 바꾸면 두 개의 버전이 남는다. 뒤늦게 같은 남색 초안에서 갈라진 청록색 수정본이 오면 `BLOCKED CONFLICT`로 멈춘다. 두 후보를 확인하고 결론을 내린 뒤 새 행에서 양쪽을 참조한다. [실제 코드](tools/replay.py)와 [출력](results/trace.json)을 대조할 수 있다.

</details>

<details><summary><b>10년치 기억을 전부 읽어야 할까?</b></summary>

하루 30건에 365일을 적용하면 10년간 109,500건이다. [모의 실험](results/scale.json)에서 전체 본문은 13,463,083자였고, 변경이 집중된 주제의 최신 한 행은 122자였다. [순서가 바뀐 기록 복구](results/replay.json)도 따로 시험했다. 이 수치는 로컬 실험값이다.

</details>

<details><summary><b>기억에 승인이라고 쓰여 있으면 실행해도 될까?</b></summary>

저장된 문구는 실행 권한을 주지 않는다. [검수 코드](rollout/review_event.py)는 검수 결과, 작성자의 채택, 실제 수정 증거를 구분한다. 외부 호출과 병합 기능이 없다.

</details>

공개본은 합성 자료로 재현한다. 개인 대화, 계정 식별자, 비공개 페이지, 운영 DB, 실행 권한은 포함하지 않는다. [검사기 로그](results/core.txt) · [초기 엔진 로그](results/lab.txt)
