# Week 10–12 · 광고 레퍼런스와 30초 기획

[화면 미리보기](overview.png) · [기획안](../PROPOSAL.md) · [PoC 실제 실행 결과](../examples/run.json)

| 화면 | 편집용 SVG |
| --- | --- |
| 01 광고 브리프 | [01-brief.svg](01-brief.svg) |
| 02 레퍼런스 근거 | [02-reference.svg](02-reference.svg) |
| 03 에이전트 구조 | [03-workflow.svg](03-workflow.svg) |
| 04 30초 타임라인 | [04-timeline.svg](04-timeline.svg) |
| 05 검수와 개인 역할 | [05-qa.svg](05-qa.svg) |

## Figma 편집

Figma 데스크톱에서 개발 플러그인을 만들고 배정받은 ID로 `manifest.template.json`의 `id`를 바꾼다. `manifest.json`으로 저장하고 `code.js` 옆에 둔 뒤 **Plugins → Development → Import plugin from manifest**로 불러온다. 실행하면 새 페이지 한 장에 다섯 프레임이 생성된다. 제목, 본문, 구분선, 시간 막대가 모두 별도의 요소이며, 레퍼런스 제목과 시간 표시는 원본 링크에 연결된다.

SVG를 직접 가져올 수도 있다. 문자 레이어를 편집하려면 위 개발 플러그인 방식을 사용한다. 웹 업로드나 Figma 데스크톱에서 실행한 링크는 아직 제공되지 않았다.

[CHANEL 공식 원본 00:10](https://www.youtube.com/watch?v=AIyVIdqaLKc&t=10s) · [Figma 매니페스트 문서](https://developers.figma.com/docs/plugins/manifest/)
