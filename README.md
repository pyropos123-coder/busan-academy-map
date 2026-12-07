# 부산 학원 지도

부산의 학원·교습소를 분야(학습·예체능)와 대상(유치~성인), 구·군으로 골라 지도에서 보는 웹페이지입니다.

**보러 가기:** https://pyropos123-coder.github.io/busan-academy-map/

## 기능

- 분야: 학습(종합·단과), 예체능(미술·음악·체육·무용), 기타(직업·자격)
- 대상: 유치·초등·중등·고등·성인 (학원 이름·교습과정 낱말로 추정)
- 구·군 선택, 학원 이름·과목 검색
- 기준 위치(지도에서 고르기 또는 내 위치)에서 가까운 순 정렬, 직선거리 표시, 카카오맵 길찾기 연결
- 차량 운행·수업 시간·운영 요일 표시 (`extra.json`에 적은 학원만)

## 구성

| 파일 | 하는 일 |
| --- | --- |
| `index.html` | 지도 페이지 (카카오맵 JavaScript SDK + 클러스터러) |
| `config.js` | 카카오 JavaScript 키 (야간 병원 지도와 같은 키) |
| `data.json` | 학원 목록 (자동 생성, 비어 있으면 예시 데이터가 보임) |
| `geocache.json` | 주소→좌표 저장소 (자동 생성, 새 주소만 좌표를 찾음) |
| `extra.json` | 차량·수업 시간·요일 (직접 관리) |
| `update_academies.py` | 나이스에서 목록을 받아 분류하고 좌표를 붙이는 스크립트 |
| `.github/workflows/update.yml` | 매주 월요일 새벽 스크립트 실행 |

## 처음 설정

1. **나이스 인증키**: open.neis.go.kr 회원가입 → 인증키 신청(무료) → 저장소 Settings → Secrets and variables → Actions 에 `NEIS_KEY` 로 저장
2. **카카오 REST API 키**: developers.kakao.com → 야간 병원 지도에 쓰는 앱 → 앱 키의 **REST API 키** 복사 → `KAKAO_REST_KEY` 로 저장
3. 카카오 앱 → 플랫폼 → Web 사이트 도메인에 `https://pyropos123-coder.github.io` 가 있는지 확인 (병원 지도용으로 이미 등록돼 있으면 그대로 됨)
4. Actions 탭 → update-academy-data → Run workflow 로 첫 실행 (주소 좌표를 처음 찾느라 10~30분 걸릴 수 있음)

인증키는 코드에 넣지 않고 Secrets 에만 저장합니다.

## 차량·수업 시간 넣기

`extra.json` 에 `"구|학원명"` 으로 적습니다. 학원명은 지도에 보이는 이름과 똑같아야 합니다.

```json
"해운대구|OO수학학원": {"bus": true, "time": "14:00~22:00", "days": "월~금", "memo": "토요일 보강반"}
```

## 데이터 출처

- 나이스 교육정보 개방 포털 「학원교습소정보」 (부산광역시교육청). 휴원·폐원과 독서실은 뺍니다.
- 지도·주소 좌표 변환: 카카오맵 / 카카오 로컬 API
