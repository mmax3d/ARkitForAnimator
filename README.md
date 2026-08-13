# ARkitForAnimators v1.0

Maya에서 Apple ARKit / Live Link Face CSV를 애니메이터용 페이셜 컨트롤러 키로 베이크하는 도구입니다.

청강 융합콘텐츠스쿨 김도형 교수

## 주요 기능

- ARKit 52 blendShape 자동 검색 및 동일 채널을 가진 여러 오브젝트 연결
- 애니메이터용 페이셜 컨트롤 리그 생성
- iPhone 촬영 폴더에서 `_raw.csv` 자동 선택 및 컨트롤러 키 베이크
- 촬영 FPS 자동 감지, Maya FPS 복원 및 타임라인 범위 자동 설정
- MOV/WAV 오디오 자동 임포트와 FFmpeg WAV 추출
- 블렌드셰이프 또는 눈 조인트 회전 출력
- 레퍼런스 및 여러 네임스페이스 캐릭터 지원
- 리그 내부 World/Head Follow 전환

## 설치

1. 이 폴더 전체를 원하는 설치 위치에 복사합니다.
2. `INSTALL_ARkitForAnimators.py`를 Maya 뷰포트로 드래그앤드롭합니다.
3. Custom Shelf에 생성된 `ARk4Anm` 버튼을 누릅니다.

`INSTALL_ARkitForAnimators.py`와 `arkit_facial_tool.py`는 항상 같은 폴더에 두세요.

## 사용 설명서

- [ARkitForAnimators v1.0 한국어 PDF 매뉴얼](docs/ARkitForAnimators_v1.0_Manual_KO.pdf)

## 요구 환경

- Autodesk Maya 2025/2026
- Python 3 / PySide2 또는 PySide6
- FFmpeg: MOV에서 WAV를 추출할 때만 필요
