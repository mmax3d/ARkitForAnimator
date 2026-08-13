# ARkitForAnimators v1.0

Maya에서 Apple ARKit / Live Link Face CSV를 애니메이터용 페이셜 컨트롤러 키로 베이크하는 도구입니다.

청강 융합콘텐츠스쿨 김도형 교수

## 주요 기능

- ARKit 52 blendShape 자동 탐색 및 다중 메시 연결
- 애니메이터용 페이셜 컨트롤 리그 생성
- iPhone 촬영 폴더에서 ARKit CSV 자동 선택
- 촬영 FPS 자동 감지, Maya FPS 복원 및 키 시간 변환
- MOV/WAV 오디오 자동 임포트와 FFmpeg 추출
- 눈 조인트 회전 출력
- 레퍼런스 및 다중 네임스페이스 캐릭터 지원
- 리그 내부 World/Head Follow 스위치

## 설치

1. 이 폴더 전체를 원하는 위치에 복사합니다.
2. `INSTALL_ARkitForAnimators.py`를 Maya 뷰포트로 드래그 앤 드롭합니다.
3. Custom Shelf에 생성된 `ARk4Anm` 버튼을 누릅니다.

`INSTALL_ARkitForAnimators.py`와 `arkit_facial_tool.py`는 항상 같은 폴더에 유지하세요.

## 요구 환경

- Autodesk Maya 2025/2026
- Python 3 / PySide
- FFmpeg는 MOV에서 WAV를 추출할 때만 필요합니다.

## 버전

- 1.0
