# 🧠 아이디어가 뻗어 나가는 메모장 (Note-App-Python 개선판)

> 원본: [q31r/Note-App-Python](https://github.com/q31r/Note-App-Python) (MIT License)
>
> 원본은 메모를 **탭**으로 하나씩 열어보는 단순한 메모장이라, 메모가 많아질수록 원하는 메모를 찾기 어렵고
> 메모끼리의 관계도 알 수 없습니다.
> 개선판은 화면 전체가 **아이디어 지도**입니다. 아이디어에서 가지를 뻗어 생각을 넓히고,
> 직접 잇지 않은 아이디어 사이의 관계는 앱이 내용을 분석해 **점선(숨은 연결)** 으로 찾아 줍니다.

![아이디어 지도](doc/preview_map.png)

## 실행 방법

```bash
python3 note.py
```

추가 설치는 필요 없습니다. (`pip3 install ttkbootstrap`이 설치되어 있으면 원본처럼 테마가 적용됩니다)
처음 실행하면 위쪽 **예시 불러오기**로 예시 마인드맵 6개(뮤지컬·여행·운동·동아리·알바·독서)를 넣어 볼 수 있습니다.

## 사용법

| 하고 싶은 것 | 방법 |
|---|---|
| 새 아이디어(중심) 만들기 | 빈 곳 **더블클릭** 또는 `새 아이디어` |
| 가지 뻗기 | 점을 클릭하고 **Tab** 또는 `가지 추가` |
| 내용 쓰기 | 점을 클릭하면 오른쪽 패널에서 제목·내용 작성 (**자동 저장**) |
| 옮기기 | 점을 끌면 그 아래 가지까지 같이 이동 / 빈 곳을 끌면 화면 이동 |
| 확대·축소 | 마우스 휠 또는 오른쪽 위 `+` `−` |
| 찾기 | 오른쪽 위 찾기 칸에 입력하면 해당 점이 노란 테두리로 강조, Enter로 이동 |
| 가운데로 | `Centered` (선택한 점) / `전체` (모두 보이게) |
| 정리 | `자동 정리` — 중심에서 바깥으로 퍼지도록 다시 배치 |

## 추가·개선한 기능 (계획서 기준)

| 계획 | 구현 |
|---|---|
| 1. 메모 작성 시 기존 메모와의 연관성 분석 | 타자를 멈출 때마다 지금 쓰는 내용과 모든 메모의 유사도를 계산 |
| 2. 관련 메모 자동 연결 | 가지로 직접 잇지 않았어도 내용이 비슷하면 지도에 **점선**으로 연결. 기준은 슬라이더로 조절 |
| 3. 흩어진 정보를 하나의 주제로 통합 | `주제별 통합` 창: 가지와 상관없이 내용이 비슷한 메모를 주제로 묶고 **통합 메모**로 합쳐 저장 |
| 4. 지식 네트워크 시각화 | 메인 화면 자체가 네트워크. 점 = 아이디어, 실선 = 가지, 점선 = 숨은 연결, 색 = 중심 아이디어 |
| 5. 작성 중인 내용과 관련된 과거 메모 추천 | 오른쪽 **관련 메모** 패널. 유사도(%)와 공통 키워드로 이유를 보여주고, ✦ 표시는 **다른 가지**에 있는 메모 |

![선택한 아이디어와 숨은 연결](doc/preview_zoom.png)

`레미제라블`을 선택하면 직접 잇지 않은 독서 가지의 `빅토르 위고 원작 읽기`가 점선으로 강조됩니다.

### 원본 문제 수정
- 저장한 메모를 수정해도 **저장되지 않던** 문제 (README에는 수정 기능이 있다고 되어 있었음) → 자동 저장
- **같은 제목**으로 저장하면 이전 메모가 덮어써져 사라지던 문제 → 메모마다 고유 id
- 저장하지 않은 "New Note" 탭에서 Delete를 누르면 **오류**가 나던 문제
- 한글이 `notes.json`에 `\uXXXX` 형태로 저장되던 문제
- 원본 형식의 `notes.json`은 처음 실행할 때 **자동으로 새 형식으로 변환** (각 메모가 중심 아이디어가 됨)

## 어떻게 관련 메모를 찾나요? (`relation.py`, 외부 라이브러리 없음)

1. **토큰화**: 메모를 단어로 나누고 한국어 조사·어미를 뗀다. (`레미제라블을` → `레미제라블`, `공부했다` → `공부`)
   3글자 이상 단어는 2글자씩도 잘라 둔다. (`플레이리스트` → `플레`, `레이`, … : 형태가 조금 달라도 연결되도록)
2. **TF-IDF**: 한 메모에 자주 나오면서 다른 메모에는 드문 단어일수록 높은 점수. (`기록`, `계획`처럼 어디에나 쓰는 말은 제외)
3. **코사인 유사도**: 두 메모의 단어 점수가 얼마나 비슷한지 0~1로 계산.
4. **숨은 연결**: 유사도가 기준 이상이면서, 이미 같은 줄기(형제·조상-자손)로 이어져 있지 않은 쌍만 점선으로 표시.
5. **주제 묶기**: 평균 연결(average linkage) 군집화 — 가장 비슷한 묶음끼리 합치다가 기준보다 낮아지면 멈춤.
6. **지도 배치** (`mindmap.py`): 중심 아이디어마다 가지를 360도로 펼치고(잎이 많은 가지에 넓은 각도),
   펼친 나무들을 겹치지 않게 나선형으로 놓는다. 새 가지는 부모의 바깥쪽 방향 중 가장 빈 자리에 생긴다.

## 성능 평가 (`python3 evaluate.py`)

예시 메모 44개(6개 주제)마다 관련 메모 상위 3개를 뽑아, 같은 주제가 몇 개 들어 있는지 측정했습니다.

```
예시 메모 44개, 주제 6개, 관련 메모 상위 3개 기준

방식                                     상위3 정확도    1위 정확도
단순 단어 일치 (기준)                            59.8%     77.3%
TF-IDF만                                  79.5%     90.9%
TF-IDF + 조사 제거                           81.1%     88.6%
TF-IDF + 조사 제거 + 2글자 조각 (최종)             83.3%     88.6%

자동 주제 묶기: 9개 주제, 묶인 메모 43/44개, 순도 95.3%
  - 뮤지컬 · 작품 · 레미제라블             7개  실제 주제: {'뮤지컬': 6, '독서': 1}
  - 제주 · 여행 · 숙소                 7개  실제 주제: {'여행': 7}
  - 축제 · 부스 · 동아리                6개  실제 주제: {'동아리': 6}
  - 운동 · 헬스장 · 러닝                6개  실제 주제: {'운동': 6}
  - 카페 · 근무 · 알바                 5개  실제 주제: {'알바': 5}
  - 독서 · 모임 · 밑줄                 4개  실제 주제: {'독서': 4}
  - 모으 · 할인 · 회전문                3개  실제 주제: {'뮤지컬': 2, '알바': 1}
  - 무대 · 후기 · 연출                 3개  실제 주제: {'뮤지컬': 3}
  - md · 굿즈 · 준비물                2개  실제 주제: {'뮤지컬': 2}
  - 기타(혼자 남은 메모)                 1개  실제 주제: {'독서': 1}
```

- 단순 단어 일치 방식보다 **상위 3개 정확도가 59.8% → 83.3%** 로 올랐습니다.
- 다른 주제 사이에서 가장 강하게 연결된 두 쌍은 일부러 숨겨 둔 관계와 같습니다:
  `레미제라블 ↔ 빅토르 위고 원작 읽기`(뮤지컬↔독서), `티켓값 모으기 ↔ 저축 목표`(뮤지컬↔알바)
- 한계: 단어가 겹치는지로 판단하기 때문에, 같은 뜻을 전혀 다른 단어로 쓰면(예: `관극` vs `공연 보기`) 연결하지 못합니다.

## 파일 구성

| 파일 | 역할 |
|---|---|
| `note.py` | 화면 (아이디어 지도 · 편집 패널 · 관련 메모 · 주제별 통합 창) |
| `mindmap.py` | 마인드맵 구조와 배치 계산 |
| `relation.py` | 연관성 분석 엔진 (토큰화, TF-IDF, 유사도, 주제 묶기) |
| `memo_store.py` | 메모 저장·불러오기 (`notes.json`) |
| `sample_notes.py` | 예시 마인드맵 6개 |
| `evaluate.py` | 추천 정확도 측정 |
| `test_memo_app.py` | 테스트 (`python3 -m unittest test_memo_app.py -v`) |

원본의 `notedark.py`(다크 테마 버전)는 새 저장 형식을 읽지 못해 삭제했습니다. (개선판은 기본이 다크 테마)

---

# (원본 README)

# Note App Python
<img src="https://github.com/Qmirdev/Note-App-Python/blob/main/doc/3.png">
This is a simple note taking app written in Python. It allows users to create, edit, and delete text notes.

**Preview of note.py** [Click me!](https://saffaridev.ir/projects/9-Note-App-Python/Notepy.mp4).

## Features

- Create new notes with a title and text content
- Edit existing notes by modifying the title and text
- Delete notes
- List all existing notes with their titles
- Save notes to a JSON file for persistence
- Load notes from the JSON file at startup
- Light & Dark UI Note

> [!NOTE]
> I'll release another version of this Python Note app soon or later with more features such as :

- Add support for formatting text content
- Include features like tags, categories, search
- Sync notes with cloud storage like Dropbox or Databases like mongodb atlas, firebase, etc.
- Build installers for Mac, Windows, Linux

## Implementation

The app is implemented in Python. It uses the json module to serialize notes to JSON for persistence.

The Note class represents a single note with a title and text content. The NoteManager class handles operations on the list of notes and loading/saving to the JSON file.

## Installation

Requires Python 3.x.

Run `pip install -r requirements.txt` to install the dependencies.

or Install them manually:

```
pip install tkinter
pip install json
pip install ttkbootstrap
```

## License

This project is licensed under the MIT license. See LICENSE for details.

## Contributing

Contributions are welcome! Please open an issue or pull request on GitHub.
