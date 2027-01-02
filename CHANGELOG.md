# 변경 내역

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

## v1.1.1 — 2026-09-11

### Mesh 직접 임포트

- 기존 `Import CSV Folder` 버튼을 `Import CSV to Ctrl rig`로 변경했습니다.
- `Import CSV to Mesh` 버튼을 추가했습니다.
- ARKit CSV를 Maya 현재 FPS의 정수 프레임으로 리샘플링한 뒤 선택한 ARKit
  BlendShape 채널에 직접 키를 생성합니다.
- 이 경로는 애니메이터 컨트롤과 ARKit 데이터/최종 출력 노드를 거치지 않습니다.
- Mesh 직접 임포트에서도 촬영 폴더의 WAV를 불러오거나 MOV에서 WAV를 추출합니다.
- Maya 2025와 Maya 2026의 DoubleLinear 노드 이름 차이를 자동 처리합니다.

### 호환성과 오디오

- Maya 2025에서는 `multDoubleLinear/addDoubleLinear`, Maya 2026 이상에서는
  `multDL/addDL`을 자동 사용해 Eye Invert 경고와 잔여 드라이버 문제를 방지합니다.
- Mesh 직접 임포트 결과에 오디오 노드, WAV 경로 및 추출 여부를 표시합니다.

## v1.1 — 2026-08-15

### VRoid 지원

- VRoid 체크 옵션과 ARKit→VRoid `Fcl_` BlendShape 리매핑을 추가했습니다.
- 눈 깜빡임, 눈웃음, 눈 크게 뜨기, 눈썹, A/I/U/O 입 모양, 웃음·슬픔·화남 등의 VRoid 채널을 지원합니다.
- `Pucker_Funnel` 값 0~1을 `Fcl_MTH_U` 0~0.5 및 `Fcl_MTH_Small` 0~1로 변환합니다.
- VRoid 모드에서는 사용하지 않는 NoseSneer 컨트롤을 생성하지 않습니다.
- VRoid 모드에서는 Squint X를 숨기고, 일반 ARKit 모드에서는 기존 cheekSquint 연결을 유지합니다.

### Emotion 컨트롤

- 얼굴 리그 옆에 선택 가능한 `Emotion` 텍스트 컨트롤을 추가했습니다.
- Joy, Angry, Sorrow, Surprised, Fun 속성을 0~1 범위로 키프레임 애니메이션할 수 있습니다.
- 속성은 각각 `Fcl_ALL_Joy`, `Fcl_ALL_Angry`, `Fcl_ALL_Sorrow`, `Fcl_ALL_Surprised`, `Fcl_ALL_Fun`에 연결됩니다.

### 애니메이션과 베이크

- 컨트롤러 채널은 정규화된 0~1 또는 -1~0 값을 유지하면서 실제 화면 이동 거리는 축소했습니다.
- 현재 타임라인 범위에서 연결된 모든 얼굴 BlendShape와 눈 조인트 회전을 직접 키로 만드는 `Bake` 기능을 추가했습니다.
- Bake 후 대상 채널은 라이브 리그 연결에서 분리되며 Maya Undo를 지원합니다.

### 리그 관리

- 툴이 생성한 리그와 매핑 노드를 제거하는 `Del. Rig` 기능을 추가했습니다.
- 삭제 시 `ARKit_FacialControls_PLACEMENT_GRP`와 `ARKit_FacialControls_WORLD_REF`도 함께 정리합니다.
- 레퍼런스 리그는 원본 보호를 위해 삭제하지 않습니다.

### 눈 조인트와 안정성

- 눈 조인트의 Horizontal/Vertical Axis를 변경해 재연결할 때 이전 회전축 연결과 드라이버가 남지 않도록 수정했습니다.
- CSV 임포트와 Channel Box/뷰포트 선택 시 Maya가 멈추는 문제를 줄이기 위한 평가 및 히스토리 처리를 개선했습니다.
- FFmpeg 실행 파일의 직접 경로, `bin` 폴더 및 중첩 배포 폴더 탐색을 개선했습니다.
- 도킹 탭 닫기 버튼, 스크롤 UI, 네임스페이스 및 다중 캐릭터 선택 동작을 개선했습니다.

## v1.0

- ARKit 52 기반 페이셜 컨트롤 리그의 최초 공개 버전입니다.
- CSV 컨트롤러 키 베이크, FPS 처리, 오디오 임포트, 눈 조인트 출력 및 Head Follow 기능을 포함합니다.
