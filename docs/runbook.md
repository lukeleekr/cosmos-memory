# 재현, 운영과 복구

[목차](../README.md) · [보안 경계](../SECURITY.md) · [검증 결과](../results)

## 로컬에서 시작하기

macOS, Python 3.12 기준이다. 먼저 저장소 루트에서 아래를 실행한다. 기본 경로는 Python 표준 라이브러리와 SQLite만 쓴다. 실제 Mac 폴더를 지정할 필요가 없다.

```sh
python3 -B tools/replay.py
python3 -B -m unittest discover -s rollout -v
python3 -B rollout/scale_cases.py
python3 -B rollout/scale_replay.py
python3 -B rollout/scale_lab.py
python3 -B lab/benchmark.py
```

assert를 점검에 쓰므로 `-O`는 쓰지 않는다. 재생 예제는 메모리에만 저장한다. 규모 실험은 임시 디스크를 이용한다. 실행 시간, 날짜, SQLite 버전은 환경별로 달라진다. 결과는 [실행 당시 메타데이터](../results/environment.json)와 함께 본다.

- [검사기 시험](../results/core.txt)은 버전·철회·영역 구분·읽기 전용 DB·검수 사건·임시 CLI를 포함한다. 소유권과 권한 시험은 일반 사용자로 수행한다.
- [26개 초기 엔진 시험](../results/lab.txt)은 `cryptography`가 이미 있는 Python에서 `(cd lab && python3 -B -m unittest discover -s tests -v)`로 재현한다. 스냅숏·복원, 잘못된 키, queue 재생, 동시 입력, 외부 출처, 승인과 실행 구분을 검사한다.
- [브라우저 확인](../results/browser.txt)은 기존 Playwright와 Chromium이 있는 환경에서 `python3 -B tools/test_browser.py`로 실행한다. UI 자체는 설치 없이 index.html 파일로 열린다.
- 파일명에 trial, probe가 있거나 CLI, MCP, hook, 로컬 모델이 필요한 실험은 기본 테스트에서 제외했다. 실제 계정이 연결된 CLI는 사용량과 외부 전송이 발생할 수 있다. 전체 파일을 일괄 실행하지 않는다.

## CLI 동작을 확인하는 최소 예제

clone한 폴더의 권한을 바꾸지 않는다. 아래 예제는 새 임시 디렉터리와 새 DB만 만든다. 종료 후 임시 사본은 자동으로 사라진다. 이 예제는 원격에서 읽어 온 것처럼 합성 행을 주입한다.

```sh
python3 -B - <<'PY'
import pathlib, shutil, sqlite3, subprocess, sys, tempfile
from contextlib import closing
sys.path.insert(0, 'rollout')
import cm
with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    for file in ['cm.py', 'topic.py']:
        shutil.copy(pathlib.Path('rollout') / file, root)
    db = root / 'cosmos.sqlite'
    with closing(sqlite3.connect(db)) as c:
        cm.setup(c)
    db.chmod(0o600)
    def call(cmd, *args, text=''):
        return subprocess.run([sys.executable, '-B', 'topic.py', cmd, 'CM3', *args],
            input=text, text=True, capture_output=True, cwd=tmp, check=True).stdout
    title = '가상 파도책'
    first = call('new', 'Codex', 'decision', title, '표지 남색, 인쇄 전')
    print(call('observe', title, text=first))
    second = call('change', 'Claude', 'decision', title, '표지 산호색, 인쇄 전', text=first)
    print(call('observe', title, text=second))
    print(call('check', title, text=second))
PY
```

## 기존 앱을 연결할 때 확인한 순서

1. 기존 지침과 hook, notify의 파일 존재 여부, 권한과 내용을 별도 로컬 위치에 백업하고 비교했다. 대상 프로젝트 밖에서 hook을 켜지 않았다. 전역 지침에 추가한 것은 관련 대화에서 공통 프로토콜을 참조하는 문구다.
2. [프로토콜](protocol.md)의 속성 다섯 개와 최신·과거 보기를 만들었다. 기존 연결이 각 DB에서 읽기와 쓰기 중 무엇을 할 수 있는지 확인했다. 시험용 연결과 권한을 운영 환경으로 복제하지 않는다.
3. 앱에는 담당 범위만 알려 준다. 공개본의 EXAMPLE 식별자로는 실제 조회를 할 수 없다. 실제 주소와 연결 정보는 로컬에만 둔다. 공개 코드에는 서비스 토큰이나 Notion 클라이언트가 없다. 앱 자체 연결이 원격 작업을 한다.
4. 한 앱에서만 값을 정하고, 다른 앱은 제목만 받아 답하게 했다. 원본 행, 선행 관계, 답변과 로컬 판정을 각각 확인했다. 실패 시 단서를 더 주었다면 새 시험 조건으로 남겼다.
5. 예전 CM2 공용 9개 주제 23행은 모두 철회 상태였다. 활성 기억으로 복제하지 않았다. CP1은 4주제 5버전의 ID를 보존했다. 기존 부모 페이지 본문은 보관했다. 이중 쓰기는 하지 않았다.

## 장애별 조치

|증상|우선 확인|중단하거나 복구할 범위|
|---|---|---|
|답이 맞지만 문서 링크가 없음|대화 기록에서 찾은 것인지 원본을 읽은 것인지|원본이 없으면 저장 성공으로 세지 않는다|
|검색 결과 없음|검색 영역, 짧은 제목, 등록 응답의 직접 링크, 도구 한도|기존 결과를 다시 쓰지 않는다|
|BLOCKED DB|기기, 파일 유무, 소유자, 링크와 접근 모드|빈 DB로 덮어쓰지 않는다|
|BLOCKED FORMAT OR PRIVACY|8개 필드, 날짜, 길이, 작성자, 허용 문자와 범위|원본은 보존하고 형식을 대조한다. 거부 규칙을 우회하지 않는다|
|BLOCKED PARENT|누락된 같은 주제 부모|마지막으로 검증된 ID 또는 NEW까지 확인한다|
|BLOCKED CONFLICT|두 최신 후보, 누락된 후속, 같은 ID 변조 여부|해당 주제만 보류한다. 명시적 결론이 있을 때만 resolve한다|
|DUPLICATE|같은 종류·주제·값 또는 동일 검수|추가 쓰기를 중단한다|
|NOT CACHED 또는 쓰기 제한|원격 성공과 로컬 실패를 나눠 확인|이미 성공한 원격 쓰기를 반복하지 않는다|
|응답이 끊김|원격 URL과 기존 동작의 결과|불명확하면 재실행하지 않는다|

## 복원과 롤백

- 잘못된 결정은 이전 값을 복사한 **새 버전**으로 정정한다. 승인을 자동 복구하지 않는다. 삭제가 필요한 때는 철회만으로 충분하다고 가정하지 않는다.
- 초기 엔진은 [backup.py](../lab/backup.py)로 일관된 SQLite 사본을 만들고 별도 키로 암호화했다. 복원에는 원래 계보의 최신 삭제 원장을 사용하고, 다른 계보의 원장, 복원 사본을 원장으로 쓰는 경우, 기존 대상 경로를 거부한다. 같은 계보의 오래된 원본 복제본을 최신 원장으로 잘못 제공하는 상황은 막지 못한다. 이 파일로 현행 CM3 DB를 복구하면 안 된다. 두 스키마가 다르다.
- 현행 Mac 사본은 작성 중인 앱을 조율한 뒤 SQLite 백업 API로 별도 파일에 보존하고 무결성을 확인한다. 잘못된 전환을 되돌릴 때는 프로그램, 프로토콜, 앱의 대상 DB, 전환 뒤에 들어온 새 행을 함께 대조한다. 복원본은 별도 위치에서 시작한다. 최신 철회와 변경을 대조하기 전에 이전 값을 답하지 않는다.
- 전원 재시작과 복구는 다르다. 새 프로세스에서 데이터 유지, 중간 종료 후 대기열 재생을 시험했다. 실제 Mac 전원 차단 후 모든 앱의 자동 재접속이나 외부 재해 복구를 입증하지는 않았다. 자동 백업이나 상시 동기화 서비스도 이 저장소에서 등록하지 않는다.

## CP1 수신기를 갱신할 때

1. 설치된 `cm.py`, `topic.py`, 운영 지침의 해시와 접근 권한을 대조한다. 검사기와 SQLite 파일은 사용자 전용 위치에서 보관한다. 공개본의 예시 ID로 운영 파일을 덮어쓰지 않는다.
2. SQLite backup API로 일관된 사본을 만들고 복사본에서 `PRAGMA integrity_check`가 `ok`인지 확인한다. 설치 직전에 원래 해시를 다시 검사한다. 같은 디렉터리에서 임시 파일을 만들고 동기화한 뒤 파일별로 교체한다. 전체 교체가 하나의 트랜잭션으로 묶이지 않으므로 교체 중에는 쓰기를 피한다.
3. 새 프로세스에서 같은 원문에 대해 `check`, `observe` 두 번, 다시 `check`를 실행한다. 실제 Notion 원문에서 주제·필드·이전·후속과 최신 행 수를 먼저 확인한다. Mac에서 기록 수가 불필요하게 늘지 않았는지 검사한다.
4. 코드에 문제가 생기면 추가 수신을 중지하고 이번에 바꾼 파일의 해시가 그대로일 때만 이전 파일로 되돌린다. 새 형식은 구버전에서 읽히지 않을 수 있다. DB 파일을 무조건 과거 사본으로 바꾸면 갱신 후 추가된 기억을 잃는다. DB 복구가 필요하면 현재본도 별도로 보관하고 격리 사본에서 무결성 검사와 누락분 대조부터 한다. 원격 행과 권한은 바꾸지 않는다.
