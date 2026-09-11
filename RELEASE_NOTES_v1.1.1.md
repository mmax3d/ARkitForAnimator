# ARkitForAnimators v1.1.1

## 주요 변경사항

- 기존 `Import CSV Folder` 버튼을 `Import CSV to Ctrl rig`로 변경했습니다.
- `Import CSV to Mesh` 버튼을 추가했습니다.
- ARKit CSV를 애니메이터 컨트롤 리그를 거치지 않고 선택한 ARKit 52
  BlendShape 채널에 직접 베이크할 수 있습니다.
- Live Link Face 촬영 FPS를 자동 감지하고 Maya 현재 FPS의 정수 프레임으로
  선형 리샘플링하여 재생 시간과 타이밍을 유지합니다.
- Mesh 직접 임포트에서도 촬영 폴더의 WAV를 Maya 타임라인에 자동 배치합니다.
- WAV가 없으면 설정된 FFmpeg를 사용해 MOV에서 48kHz WAV를 추출합니다.
- Maya 2025와 Maya 2026의 DoubleLinear 노드 이름 차이를 자동 처리합니다.
- Eye Joint의 `Invert H`/`Invert V` 변경 시 Maya 2026에서 표시되던 legacy node
  경고와 이전 드라이버 노드 누적 문제를 방지했습니다.

## 설치

1. `ARkitForAnimators-v1.1.1.zip`을 내려받아 원하는 고정 폴더에 압축 해제합니다.
2. `INSTALL_ARkitForAnimators.py`를 Maya 뷰포트로 드래그 앤 드롭합니다.
3. Custom Shelf의 `ARk4Anm` 버튼으로 실행합니다.

## 호환성

- Autodesk Maya 2025 / 2026
- Python 3, PySide2 / PySide6
- FFmpeg는 MOV에서 WAV를 추출할 때만 필요합니다.
