# 광고 레퍼런스 검토와 숏폼 기획

광고 브리프와 직접 확인한 장면 기록을 입력하면 출처 정리, 세로형 숏폼 시퀀스, 검수 보고서를 만드는 개인 프로젝트다. Python 3.10 이상과 표준 라이브러리로 실행한다.

```sh
python3 -B ad_pipeline.py run examples/chanel-brief.json --output examples/run.json
python3 -B -m unittest -v
```

[CHANEL 공식 영상의 10초 지점](https://www.youtube.com/watch?v=AIyVIdqaLKc&t=10s)을 확인해 작성한 입력 기록과 [실행 산출물](examples/run.json)을 포함했다. 참가자의 이름, 개인 자료, 비밀값, 광고 영상 원본을 저장할 필요가 없다.

Supervisor가 각 작업자를 별도의 Python 프로세스로 실행하고 JSON으로 결과를 넘긴다. 이번에 검증한 모드는 로컬 규칙 기반이다. URL 구조와 제공된 재생 확인 기록을 사용하며 인터넷 재생을 자동으로 검증하는 기능은 다음 단계다. [시스템 프롬프트](agents/)는 모델을 붙일 때의 역할 설계이며, 이 버전의 검증에는 모델 호출이 없다. [개인 기획안](PROPOSAL.md)에 Figma 구성, 역할, 기술 스택과 검수 범위를 정리했다.

## Week 14 · 사람 검수

LangGraph와 SQLite를 사용해 검수자가 현재 기획안을 승인, 수정 요청 또는 반려한다. 수정안은 다시 자동 검수한 뒤 사람 검수로 돌아간다. [실행 방법과 흐름](WEEK14.md)과 [검수 실행 결과](examples/week14-review-demo.json)를 확인할 수 있다.
