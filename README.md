# Astra Viewer — Orbbec Astra Mini on Apple Silicon

Orbbec Astra Mini (USB `2bc5:0404`, OpenNI 프로토콜) 를 **모든 Apple Silicon 맥 (M1 이후, macOS 11 Big Sur 이상)** 에서 쓰기 위한 드라이버 빌드와 뷰어 앱.
Orbbec SDK v2 는 이 모델을 지원하지 않으므로, 오픈소스 OpenNI2 PS1080 드라이버를 arm64 + Orbbec USB ID 로 패치해 사용한다.

## 앱 (Astra Viewer)
Qt(PySide6) 기반 다크 UI. 카메라는 별도 스레드에서 돌아서 화면이 멈추지 않는다.

- 보기: `깊이 + 컬러` (640×480 @30fps) · `깊이 + IR` (640×480 @30fps) · `HD 컬러` (1280×960 @~6.5fps, 깊이 없음)
- 깊이 화면에 마우스를 올리면 그 지점 거리 표시, 하단에 색상 범례(가까움–멂)
- 레이저 on/off, 일시정지(발열 감소), 스냅샷

| 키 | 동작 |
|---|---|
| TAB | 컬러 ↔ IR |
| H | HD 컬러 on/off |
| L | 레이저 on/off (꺼지면 깊이 측정 멈춤) |
| P | 일시정지 / 재개 (모든 스트림 off) |
| SPACE | 스냅샷 → `~/Pictures/Astra Viewer/` (`*_depth_mm.png` = 16bit, 값 = mm) |
| Q / ESC / Cmd+Q | 종료 |

키는 한글 입력 상태에서도 동작한다.

## 설치 / 빌드
필요: Apple Silicon 맥, [python.org 의 Python 3.11 설치 파일](https://www.python.org/downloads/macos/)
(Homebrew Python 은 빌드한 macOS 버전에서만 돌아가므로 배포용 앱에는 쓰지 않는다)

```sh
./setup.sh                          # venv 생성 + 패키지 설치
venv/bin/python app/astra_viewer.py # 바로 실행
./app/build.sh                      # 또는 .app 빌드 → ~/Applications/Astra Viewer.app
```

`app/runtime/` 에 빌드된 드라이버(arm64, macOS 11+)가 들어 있으므로 OpenNI2 를 직접 빌드할 필요는 없다.

### macOS 11 지원을 위한 버전 선택
앱에 들어가는 모든 바이너리의 최소 macOS 가 11.0 이 되도록 맞췄다.
- Python 3.11 (python.org) · PySide6 6.5 (macOS 11 을 지원하는 마지막 Qt) · numpy 1.26 (`macosx_11_0_arm64` 휠 강제 설치)
- OpenCV 는 쓰지 않음 (색상 변환·컬러맵·PNG 저장은 numpy + Qt)
- OpenNI2 / libusb 는 `-mmacosx-version-min=11.0` 으로 빌드

다른 맥에서 처음 열 때 "확인되지 않은 개발자" 경고가 뜨면 앱을 우클릭 → 열기.

### 드라이버를 직접 빌드하려면
필요: Xcode Command Line Tools, Homebrew `libusb` (헤더용)
```sh
git clone https://github.com/structureio/OpenNI2.git
cd OpenNI2 && git checkout 3b787cc8b06e4129d1c5d7daf99e04413ac42266
git apply ../astra-arm64.patch
make -C ThirdParty/PSCommon/XnLib/Source PLATFORM=Arm64 CFG=Release
make -C Source/Core PLATFORM=Arm64 CFG=Release
make -C Source/Drivers/PS1080 PLATFORM=Arm64 CFG=Release
# 결과: Bin/Arm64-Release/{libOpenNI2.dylib, OpenNI2/Drivers/libPS1080.dylib}
# app/runtime 에 복사한 뒤 libPS1080 의 libusb 경로를 @loader_path 로 변경:
#   install_name_tool -change /opt/homebrew/opt/libusb/lib/libusb-1.0.0.dylib @loader_path/libusb-1.0.0.dylib libPS1080.dylib
#   codesign --force -s - libPS1080.dylib
```

libusb (1.0.30) 도 macOS 11 용으로 소스에서 빌드:
```sh
CFLAGS="-arch arm64 -mmacosx-version-min=11.0 -O2" LDFLAGS="-arch arm64 -mmacosx-version-min=11.0" \
  ./configure --disable-static && make
install_name_tool -id @loader_path/libusb-1.0.0.dylib libusb/.libs/libusb-1.0.0.dylib
```

## 패치 내용 (`astra-arm64.patch`)
- 빌드 시스템: `arm64` 를 64bit `Arm64` 플랫폼으로 인식 (최소 macOS 11.0), Homebrew 경로 `/opt/homebrew`
- PS1080 드라이버: Orbbec USB ID `2bc5:0401–0404, 0407` 추가
- USB: macOS 에서 버스 번호 0 으로 잡히는 포트도 열리도록 수정 (원본은 bus 0 을 잘못된 경로로 거부)
- OpenNI Core: 장치 열기 실패 후 재시도 시 NULL 장치로 크래시하던 버그 수정


## 폴더
- `app/astra_viewer.py` — 앱 소스
- `app/runtime/` — 앱에 들어가는 드라이버 (libOpenNI2, libPS1080, libusb)
- `app/build.sh`, `app/make_icon.py` — .app 빌드 + 아이콘 생성
- `setup.sh`, `requirements.txt` — 개발 환경(venv) 생성
- `test/` — 저수준 테스트 코드 (depth_test, usbdesc)

## 이 기기에서 확인된 하드웨어 제약
- IR 과 컬러는 같은 USB 엔드포인트 → 동시에 못 켬
- depth + IR 은 둘 다 640x480 일 때만 정상 (해상도 다르면 depth = 0)
- 컬러는 입력 포맷을 비압축 YUYV(7) 로 설정해야 함 (기본 압축 YUV 는 corrupt 로 버려짐)
- 1280x960 컬러는 RGB888/YUV422 출력만, depth 와 동시 불가 / 1280x720 은 깨진 영상
- 깊이 게인 속성은 효과 없음, 레이저 속성(0x1080E007)은 쓰기 전용이고 스트림 시작 시 다시 켜짐

## 라이선스
- OpenNI2 (`app/runtime/libOpenNI2.dylib`, `libPS1080.dylib`, `astra-arm64.patch`): Apache License 2.0
- libusb (`app/runtime/OpenNI2/Drivers/libusb-1.0.0.dylib`, 1.0.30 소스 빌드): LGPL-2.1
- Turbo 컬러맵 데이터: Google, Apache License 2.0
