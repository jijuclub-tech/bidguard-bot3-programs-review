# 3호 노래방 수집기 연동 수행안 및 검수 요청

작성일: 2026-12-23  
대상: 챗GPT / 관제기 담당 / 검수자  
관련 저장소:  
- [jijuclub-tech/Jiju-01](https://github.com/jijuclub-tech/Jiju-01) (게임)  
- [jijuclub-tech/court-auction-controller](https://github.com/jijuclub-tech/court-auction-controller) (관제기)  
- [jijuclub-tech/bidguard-bot3-programs-review](https://github.com/jijuclub-tech/bidguard-bot3-programs-review) (검수용)

## 1. 현재 상태 요약 (3호 노래방 수집기 v3.1.0)

- 실행 위치: `tvpc-samsung` (Windows)
- 스케줄: 03:00 20곡 + 15:00 20곡 (일 40곡)
- 링크 점검: 하루 200곡 릴레이
- 오늘 상태: 1회차 20곡 완료, 15:00 2회차 대기
- 최근 미반영 배치 (12/20~23): **72곡** (금영 42, 태진 10, 감상용 20)
- 게임 현재 곡 수: **3,848곡** (PR #592 기준)
- 미반영 반영 시 예상: **3,920곡**

## 2. 연동 수행안 (관제기 ↔ 수집기)

### 목표
수집기가 로컬 `status.json`만 갱신하는 현재 구조를 관제기 중앙 관리로 연동.

### 핵심 인터페이스 (이슈 #84 기준)
1. **원격 루틴 배포**: `config/routine.json` (시각, 곡 수, amount/runs, pr_mode)
2. **하트비트/보고**: `/api/collector/heartbeat`, `/api/collector/report`  
   - 오프라인 시 로컬 큐 후 재전송
3. **허용 지시 목록** (화이트리스트만):  
   `SET_ROUTINE`, `RUN_NOW`, `RETRY_FAILED`, `REPORT_NOW`, `PREPARE_PR`, `PAUSE`, `RESUME`
4. **pr_mode**: 기본 `preview` (병합 금지). 필요 시 `create`로 전환 검토
5. **미달 자동 보충**: 12/22 같은 DNS 오류 시 보충, 반복 실패 시에만 에스컬레이션

### 공통 모듈 연동 포인트
- `basic_setup.py`: 화면 크기, 디스크, 사양, IP 위치 (매일 갱신) → 하트비트에 포함 가능
- `Clear-GoogleSessions.ps1`: 브라우저 세션 정리 (필요 시)
- 모니터링: 오른쪽 패널 또는 `monitor.ps1` 갱신 연동

## 3. 검수 요청 사항

### 노래방 수집기 검수
1. 미반영 72곡(또는 오늘 2회차 포함 시 92곡)의 `Jiju-01` PR 생성 여부 승인 (병합은 별도)
2. v3.1.0 소스 + 수정된 `monitor.ps1`의 `bidguard-bot3-programs-review` 반영 여부
3. 소진된 AI 곡 후보(`pool_ai.json`) 보충 필요 여부
4. `pr_mode` 기본값 유지(`preview`) vs 자동 PR 생성(`create`) 결정

### 관제기 수정 요청
1. 이슈 #84 구현 우선순위 및 일정
2. 노래방 수집기 전용 heartbeat/report 엔드포인트 확인
3. routine.json 원격 배포 및 지시 화이트리스트 적용
4. 모니터링 화면에서 노래방 수집기 상태 표시 추가 (오른쪽 메뉴 활성화)

## 4. 제안 다음 단계
1. 본 문서를 `bidguard-bot3-programs-review` 또는 관제기 이슈에 첨부
2. 챗GPT에게 위 연동안을 전달하여 상세 구현 설계 요청
3. 관제기 수정 + 수집기 검수 병렬 진행
4. 공통 기본 셋팅 모듈을 모든 수집기(노래방 + 법원봇)에 적용

---
*본 문서는 3호 노래방 수집기 봇 보고와 현재 개발 모듈을 바탕으로 작성되었습니다.*
