# Week 14 · 광고 숏폼 기획안의 사람 검수

광고 레퍼런스와 30초 숏폼 기획을 다루던 개인 프로젝트에 LangGraph 기반 Human in the Loop를 추가했다. 기존 레퍼런스 분석, 기획, 자동 검수 작업자를 이어서 사용한다.

```mermaid
flowchart LR
    A[레퍼런스 확인] --> B[기획안 작성]
    B --> C[Evaluator · 자동 검수]
    C --> D{사람 검수}
    D -->|승인 및 자동 검수 통과| E[승인본 내보내기]
    D -->|수정 요청| F[Optimizer · 지정 숏의 연출 수정]
    F --> C
    D -->|반려| G[종료]
```

## 실행

Python 3.10 이상에서 가상 환경에 의존성을 설치한다. 실행할 때 같은 SQLite 파일과 같은 `--thread`를 지정하면 프로세스를 종료한 뒤에도 검수 중인 버전을 다시 열 수 있다.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-review.txt
python -B ad_pipeline.py review --thread review-01 start examples/chanel-brief.json
python -B ad_pipeline.py review --thread review-01 status
```

자동 검수 뒤 `awaiting_review`가 나오면 출처, 네 개 숏의 시간과 연출, 검수 항목을 보고 결정한다. 이 예시에서는 2번 숏의 연출을 수정한다.

```sh
python -B ad_pipeline.py review --thread review-01 decide revise --revision 1 --shot 2 \
  --note '입술에 닿는 순간과 제품 케이스를 같은 프레임에서 읽을 수 있게 수정한다.' \
  --direction '립스틱이 윗입술에 닿는 순간을 45도 사선 근접 숏으로 담는다. 케이스의 색과 형태가 가려지지 않도록 손의 각도를 조정한다.'
python -B ad_pipeline.py review --thread review-01 status
python -B ad_pipeline.py review --thread review-01 decide approve --revision 2 \
  --note '입술 접점과 제품 가독성을 검토했다.'
python -B ad_pipeline.py review --thread review-01 export > reviewed.json
```

- `revise`는 검수자가 지정한 숏의 연출을 교체한 뒤, 자동 검수를 다시 실행하고 새 버전에서 멈춘다. 출처와 타임라인은 그대로 사용한다.
- `approve`는 현재 버전의 자동 검수가 통과했을 때만 가능하다. 같은 검수 건에서 두 번 결정하거나 이전 버전을 승인하는 요청은 처리하지 않는다.
- `reject --revision 2 --note '반려 사유'`는 사유를 남기고 검수를 종료한다. 작업자 실행이 중단됐다면 `status`로 확인하고 `continue`로 이어서 실행할 수 있다.
- `--db`를 생략하면 `.review.sqlite3`를 사용한다. DB에는 입력과 검수 의견이 저장된다. `export`는 승인본과 결정 이력을 JSON으로 출력한다.

## 레퍼런스와 새 연출 비교

| CHANEL 원본에서 확인한 장면 | 새 숏폼의 2번 숏 |
| --- | --- |
| [00:10 공식 영상](https://www.youtube.com/watch?v=AIyVIdqaLKc&t=10s). 거울 앞 인물의 옆얼굴, 손, 립스틱이 한 프레임에 있고 립스틱이 윗입술에 닿는다. | 00:06.000–00:14.100. 45도 사선 근접 숏에서 가상 제품이 윗입술에 닿는 순간을 담는다. 케이스가 손가락 뒤로 가려지지 않도록 제품 각도를 조정한다. |

레퍼런스에서 가져온 것은 사용 동작과 제품 외형을 동시에 읽을 수 있는 구성이다. 위 비교의 오른쪽은 데모에서 검수 명령으로 수정하고 승인한 촬영 지시문의 예시다.

## 검증 기록

[실행 결과](examples/week14-review-demo.json)에 CHANEL 00:10을 사용한 기획안의 1차 대기, 2번 숏 수정, 2차 대기, 승인본과 차단 응답을 담았다. 각 명령을 별도 프로세스로 실행해 SQLite에 저장된 검수 상태가 이어지는 것을 확인했다.

```sh
python -B -m unittest -v
```

Evaluator는 출처 링크, 타임코드 상태, 30초 타임라인, 9:16 형식을 검사한다. Optimizer는 검수자의 수정 내용을 기획안에 반영한다. 이 실행은 규칙 기반 검증이며, 영상 제작과 실제 사용자 평가 결과는 별도다.

[LangGraph의 interrupt 문서](https://docs.langchain.com/oss/python/langgraph/interrupts) · [SQLite 체크포인트 문서](https://pypi.org/project/langgraph-checkpoint-sqlite/)
