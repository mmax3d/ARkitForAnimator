# ARkitForAnimators v1.1.1

Autodesk Maya에서 Apple ARKit / Live Link Face CSV를 애니메이터용 페이셜 컨트롤 리그에 베이크하는 도구입니다.

청강 융합콘텐츠스쿨 김도형 교수

## 주요 기능

- ARKit 52 BlendShape 자동 검색 및 동일 채널을 가진 여러 BlendShape 노드 연결
- 애니메이터용 페이셜 컨트롤 리그 자동 생성
- iPhone 촬영 폴더에서 `_raw.csv` 자동 선택 및 컨트롤러 키 베이크
- 촬영 FPS 자동 감지, Maya FPS 복원 및 타임라인 범위 자동 설정
- MOV와 같은 이름의 WAV 자동 임포트 또는 FFmpeg를 이용한 WAV 추출
- BlendShape 또는 눈 조인트 회전 출력 지원
- 네임스페이스와 레퍼런스 캐릭터, 다중 캐릭터 지원
- World/Head Follow 전환 컨트롤
- 현재 타임라인의 BlendShape 및 눈 조인트 출력 베이크
- 생성 리그 안전 삭제
- CSV를 현재 Maya FPS로 리샘플링하여 ARKit BlendShape 채널에 직접 키 생성

## v1.1.1 주요 변경사항

- `Import CSV Folder`를 `Import CSV to Ctrl rig`로 명확하게 변경
- `Import CSV to Mesh` 추가: ARKit CSV를 컨트롤 리그 없이 BlendShape에 직접 베이크
- 60fps 등의 촬영 데이터를 Maya 현재 FPS의 정수 프레임으로 선형 리샘플링
- Mesh 직접 임포트에서도 WAV 자동 임포트 및 FFmpeg MOV 오디오 추출 지원
- Maya 2025/2026 DoubleLinear 노드 이름을 자동 감지하여 Eye Invert 경고 제거

## v1.1 주요 변경사항

- VRoid 모드와 ARKit→VRoid `Fcl_` BlendShape 리매핑 추가
- VRoid 전용 `Emotion` 컨트롤과 Joy, Angry, Sorrow, Surprised, Fun 채널 추가
- VRoid/일반 ARKit 모드에 따라 Squint X와 NoseSneer 컨트롤 구성을 자동 전환
- 컨트롤 채널 값은 0~1 또는 -1~0을 유지하면서 뷰포트 이동 거리를 축소
- `Pucker_Funnel`을 `Fcl_MTH_U` 0~0.5와 `Fcl_MTH_Small` 0~1에 연결
- 눈 조인트 회전축을 변경해 재연결할 때 이전 축 연결을 완전히 제거
- `Bake`와 `Del. Rig` 버튼 추가
- Emotion 텍스트 컨트롤 표시 및 초기 배치 개선
- FFmpeg 폴더 탐색과 기존 리그 정리 동작 개선

전체 변경 내역은 [CHANGELOG.md](CHANGELOG.md)를 확인하세요.

## 설치

1. 이 저장소를 ZIP으로 다운로드하거나 Clone합니다.
2. 폴더 전체를 원하는 설치 위치에 둡니다.
3. `INSTALL_ARkitForAnimators.py`를 Maya 뷰포트로 드래그 앤 드롭합니다.
4. Custom Shelf에 생성된 `ARk4Anm` 버튼을 클릭합니다.

## CSV 임포트 모드

- `Import CSV to Ctrl rig`: 기존 방식으로 촬영 폴더의 ARKit 데이터를 애니메이터
  컨트롤러 키에 베이크합니다.
- `Import CSV to Mesh`: 컨트롤 리그를 거치지 않고 선택한 ARKit BlendShape 채널에
  직접 키를 생성합니다. 촬영 FPS를 자동 감지하고 Maya의 현재 FPS로 리샘플링하여
  재생 시간과 타이밍을 유지합니다. 촬영 폴더의 WAV를 함께 불러오며, WAV가 없으면
  설정된 FFmpeg로 MOV 오디오를 추출한 후 Maya 타임라인에 배치합니다.

Maya 2025에서는 `multDoubleLinear/addDoubleLinear`, Maya 2026 이상에서는 이름이
변경된 `multDL/addDL` 노드를 자동 선택합니다.

`INSTALL_ARkitForAnimators.py`와 `arkit_facial_tool.py`는 같은 폴더에 두세요.

## 매뉴얼

- [ARkitForAnimators v1.0 한국어 PDF 매뉴얼](docs/ARkitForAnimators_v1.0_Manual_KO.pdf)

> v1.1.1의 신규 기능은 위 변경사항과 CHANGELOG를 참고하세요.

## 요구 환경

- Autodesk Maya 2025/2026
- Python 3 / PySide2 또는 PySide6
- FFmpeg: MOV에서 WAV를 추출할 때만 필요
