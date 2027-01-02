# ARkitForAnimators v1.2.1

Autodesk Maya에서 Apple ARKit / Live Link Face CSV를 애니메이터용 페이셜 컨트롤 리그에 베이크하는 도구입니다.

청강 융합콘텐츠스쿨 김도형 교수

[V1.2.1 설치 ZIP 다운로드](https://github.com/mmax3d/ARkitForAnimator/releases/download/v1.2.1/ARkitForAnimator-1.2.1.zip)

[V1.2.1 한국어 PDF 매뉴얼 다운로드](https://github.com/mmax3d/ARkitForAnimator/releases/download/v1.2.1/ARkitForAnimators_v1.2.1_Manual_KO.pdf)

## v1.2.1 — VRoid 페이셜 캡처 개선

- 턱 열림과 입 닫힘을 함께 계산하고, 미소와 A·O·U 모음이 겹칠 때 입이 과도하게 벌어지는 현상을 줄였습니다.
- 입술 상하 이동과 말아 넣기를 반영하고, 눈을 감을 때 찡그림의 영향을 줄였습니다.
- VRoid 컨트롤 리그와 Import CSV to Mesh가 같은 표정 변환식을 사용합니다. 리그에서는 Detail 52에 원본 키를 유지합니다.

기존 VRoid 리그는 씬 복사본에서 새로 생성하고 원본 CSV를 다시 적용하세요. Import CSV to Mesh는 기존 연결을 교체하므로 리그 없는 복사본에서 사용하세요.

## v1.2 — 2027-01-02

- **Detail 52**에 ARKit 52개 채널을 8개 그룹으로 나눠 각각 키로 기록합니다. 얼굴 안쪽 25개 컨트롤러로 원본 키를 유지하며 표정을 강화하거나 약화할 수 있습니다.
- 입꼬리는 바깥쪽으로만 늘어납니다. 입 전체 이동은 MouthShift, 양쪽 볼 부풀리기는 CheekPuff로 분리했습니다. 눈동자에는 원형 가이드를 추가했습니다.
- Facial Picker에서 Maya 선택이 노란색으로 표시됩니다. Shift+클릭으로 개별 선택을 전환합니다. 그룹은 일부 선택 시 나머지를 추가하고 전체 선택 시 해당 그룹만 해제합니다.
- Sel. ALL은 전체, Corrections는 보정용, Detail 52는 캡처용 컨트롤러를 선택합니다.
- 리그 임포트는 씬 FPS를 바꾸지 않고 촬영 시점에 키를 기록합니다. Mesh 직접 임포트는 기존처럼 씬 FPS로 리샘플링합니다.

### 업데이트 전에

씬 복사본에서 새 리그를 생성하세요. 이전 컨트롤러 키는 자동 변환되지 않으며 기존 보정값과 합산될 수 있습니다. 리그 생성은 기존 BlendShape 연결을 교체할 수 있습니다. 리그 임포트에는 52개 열과 0~1 범위 값이 필요하며 재임포트하면 Detail 키를 교체합니다. Timecode만 있는 파일은 FPS와 행 순서를 사용합니다.

## 주요 기능

- ARKit 52 BlendShape 자동 검색 및 동일 채널을 가진 여러 BlendShape 노드 연결
- 애니메이터용 페이셜 컨트롤 리그 자동 생성
- iPhone 촬영 폴더에서 `_raw.csv` 자동 선택 및 컨트롤러 키 베이크
- 촬영 FPS 자동 감지, Maya FPS 유지 및 타임라인 범위 자동 설정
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
4. Custom Shelf에 생성된 `ARkitForAnimators v1.2.1` 버튼을 클릭합니다.

## CSV 임포트 모드

- `Import CSV to Ctrl rig`: 촬영 폴더의 ARKit 데이터를 Detail 52
  컨트롤러 키에 베이크합니다.
- `Import CSV to Mesh`: 컨트롤 리그를 거치지 않고 선택한 ARKit BlendShape 채널에
  직접 키를 생성합니다. 촬영 FPS를 자동 감지하고 Maya의 현재 FPS로 리샘플링하여
  재생 시간과 타이밍을 유지합니다. 촬영 폴더의 WAV를 함께 불러오며, WAV가 없으면
  설정된 FFmpeg로 MOV 오디오를 추출한 후 Maya 타임라인에 배치합니다.

Maya 2025에서는 `multDoubleLinear/addDoubleLinear`, Maya 2026 이상에서는 이름이
변경된 `multDL/addDL` 노드를 자동 선택합니다.

`INSTALL_ARkitForAnimators.py`와 `arkit_facial_tool.py`는 같은 폴더에 두세요.

## 매뉴얼

- [v1.2.1 한국어 매뉴얼 보기](docs/ARkitForAnimators_v1.2.1_Manual_KO.pdf) — Maya 2026 실제 화면으로 설치, CSV 가져오기, 피커, VRoid, 베이크를 설명합니다.
- [이전 버전: v1.0 한국어 매뉴얼](docs/ARkitForAnimators_v1.0_Manual_KO.pdf)

## 요구 환경

- Autodesk Maya 2025/2026
- Python 3 / PySide2 또는 PySide6
- FFmpeg: MOV에서 WAV를 추출할 때만 필요
