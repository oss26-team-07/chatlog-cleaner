
# chatlog-cleaner

다국어 채팅 기록을 불러와 정제하고, 전화번호와 이메일 같은 개인정보를 마스킹하는 Python 패키지입니다.

## 1. What it does

`chatlog-cleaner`는 여러 언어가 섞인 채팅 기록을 전처리하는 Python 패키지입니다.

채팅 기록을 분석하거나 데이터셋으로 공유하려는 사용자가 시간 형식이 다른 메시지, 시스템 메시지, 노출된 개인정보를 직접 정리해야 하는 반복 작업을 줄여 줍니다.

주요 기능은 다음과 같습니다.

- UTF-8 인코딩의 다국어 채팅 기록 불러오기
- 메시지별 시간, 발언자, 발언 내용 파싱
- 시간 형식 통일
- 메시지를 시간순으로 정렬하고, 시간이 같으면 원본 순서 유지
- 미리 정의된 패턴의 시스템 메시지 제거
- 정규표현식을 이용한 전화번호와 이메일 마스킹

정제된 채팅 기록은 입력 파일과 같은 형식의 새로운 UTF-8 파일로 저장합니다. 원본 파일은 수정하지 않으며, 전화번호와 이메일이 마스킹된 부분을 제외한 발언 내용은 원문 그대로 보존합니다.

이름과 주소 등 전화번호·이메일 이외의 개인정보 마스킹, 번역, 이미지 및 파일 첨부 처리는 지원 범위에 포함되지 않습니다. 비표준 형식의 개인정보나 정의되지 않은 시스템 메시지는 처리되지 않을 수 있으므로 결과를 직접 확인해야 합니다.

## 2. Installation

TestPyPI에서 `chatlog-cleaner` 0.1.0을 설치합니다.

```bash
pip install -i https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ chatlog-cleaner==0.1.0
```

## 3. Quick start

채팅 기록 파일을 불러와 전처리한 뒤 새로운 파일로 저장하는 것을 목표로 합니다.

예시 입력 파일:

```text
chat.txt
```

예시 출력 파일:

```text
chat_clean.txt
```

전처리 과정은 다음과 같습니다.

1. 채팅 기록 파일 불러오기
2. 메시지 파싱
3. 시간 형식 통일 및 정렬
4. 시스템 메시지 제거
5. 전화번호와 이메일 마스킹
6. 정제된 결과를 새 파일로 저장

다음 실제 Python 사용 예시는 전화번호와 이메일이 포함된 문자열에서 개인정보를 마스킹하는 방법입니다.
from chatlog_cleaner import mask_pii

message = "연락처 010-1234-5678, 이메일 kim@example.com"
cleaned_message = mask_pii(message)

print(cleaned_message)

실행 결과:
연락처 [PHONE], 이메일 [EMAIL]

## 4. Dependencies

- Python: 3.10 이상
- 기본 실행 의존성: 없음
- 선택 AI 의존성: `huggingface-hub` 및 Qwen3.5를 지원하는 로컬 `llama.cpp`
- Build backend: Hatchling

### Optional AI mode (from a source checkout)

일반 설치는 모델을 받지 않습니다. AI를 사용할 때만 선택 의존성을 설치한 후 모델 다운로드 명령을 실행합니다. 모델 한 개를 Hugging Face 캐시에 저장하며 약 2.71 GB가 필요합니다.

```bash
python -m pip install '.[ai]'
chatlog-cleaner-install-ai
```

모델을 별도 폴더에 저장하려면 `chatlog-cleaner-install-ai --model-dir <directory>`를 사용하고 `CHATLOG_CLEANER_MODEL`에 출력된 파일 경로를 지정합니다. 이미 GGUF 파일이 있다면 같은 환경 변수로 지정할 수 있습니다. `llama` 또는 `llama-server`를 `PATH`에 추가하거나 `CHATLOG_CLEANER_LLAMA`에 실행 파일 경로를 지정합니다.

```python
from chatlog_cleaner import load_chat, parse_messages

lines = load_chat("examples/chat.txt")
review = {}
messages = parse_messages(lines, review=review)
```

기본 호출과 `mode="normalized"`는 문서 전체에서 반복되는 구분자와 숫자 구조, 화자의 반복 빈도를 비교해 필드 경계를 추정합니다. 원문을 표준 형식으로 바꿔서 입력할 필요가 없습니다. 일치하는 행은 로컬 코드가 직접 처리합니다. 일치하지 않는 행은 로컬 Qwen에 전달해 시간, 발신자, 본문을 직접 추출합니다. 문서에서 반복되는 구조와 원문을 대조하고, 이어지는 문장인지 불분명할 때는 앞뒤 내용을 다시 확인합니다. 공통 구조가 불확실하면 전체 입력에 모델이 필요할 수 있습니다. 추론 중 모델 다운로드는 하지 않습니다.

- 이전 버전과 달리 `mode="normalized"`도 예외 구간에 모델을 사용할 수 있습니다. 여러 형식이 섞이거나 시간과 화자를 구별할 단서가 부족하면 잘못 나눌 수 있습니다.
- 기본 호출과 `mode="normalized"`에서 로컬 모델이나 실행 도구가 없으면 해석하지 못한 줄만 원문과 줄 번호로 보존합니다. `review["fallback_count"]`에 해당 줄 수가 기록됩니다.
- `mode="ai"`는 전체 입력을 모델로 검토하므로 모델이 없으면 오류를 냅니다. 실행 중 발생하는 추론 오류는 모든 모드에서 호출자에게 전달합니다.
- `speaker`가 비어 있어도 발신자를 확인하지 못한 메시지일 수 있습니다. `status="无法确认"`인 행은 기본적으로 보존합니다. 기존 시스템 알림 후보 중 같은 원문에 대한 두 가지 독립적인 질문에서 모두 알림으로 판단한 경우에만 `is_system=True`로 표시해 필터링합니다. 두 판단 모두 같은 모델을 사용하므로 오판 가능성이 있습니다.
- 결과는 `time`, `speaker`, `text`를 포함합니다. 불확실한 구간은 원문과 줄 번호를 보존합니다. `review`에는 직접 처리한 메시지 수, AI 처리 줄 수, 메시지별 출처와 검토 내역이 기록됩니다. 검토 통과 수는 실제 정확도를 뜻하지 않습니다.

## 5. Tests

```bash
pip install -e . pytest
pytest
```

## 6. Documentation

- [Project proposal](docs/proposal.md): 프로젝트 목적, 사용자 및 개발 범위
- [API reference](docs/api.md): 공개 함수 및 docstring 기반 API 문서
- [Team rules](docs/team-rules.md): 브랜치, PR, 리뷰 및 머지 규칙
- [Documentation 
site](https://oss26-team-07.github.io/chatlog-cleaner/)

## 7. Release

TODO: 정식 PyPI 배포 후 릴리스 버전 및 설치 방법을 추가합니다.

## 8. Team

| Name | Contribution |
|---|---|
| 서울아논 | 패키지 설정, 빌드 및 TestPyPI 업로드 |
| 심예린 | TestPyPI 설치 확인 |
| 강선아 | README 작성 및 `normalize_time` 구현 |
| 목행창 | README 리뷰 |
| 최은서 | README 리뷰 |

팀 작업 규칙은 [team-rules.md](docs/team-rules.md)를 참고합니다.

## 9. License

MIT License. 자세한 내용은 [LICENSE](LICENSE)를 참고하세요.
