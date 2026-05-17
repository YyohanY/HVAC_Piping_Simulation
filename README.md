# Water Network Simulator MVP

물 배관 시스템에서 **펌프 운전점**과 **밸브 개도율** 변화가 유량/압손에 미치는 영향을 보기 위한 1차 MVP입니다.

## 현재 기능

- 물 전용 비압축성 유체 계산
- 펌프 곡선: `H = H0 - a * Q^2`
- 배관 마찰손실: Darcy-Weisbach
- 밸브 손실: 개도율 기반 `K` 모델
- 직렬 배관 + 직렬 밸브 + 펌프 1대 운전점 계산
- PySide6 기반 간단 UI
- 계산 모듈과 UI 모듈 분리
- 에러 발생 시 traceback 표시

## 설치

```bash
pip install -r requirements.txt
```

## 실행

```bash
python main.py
```

## 테스트 실행

```bash
python examples/run_basic_case.py
```

## 프로젝트 구조

```text
water_network_simulator/
├─ main.py
├─ requirements.txt
├─ water_sim/
│  ├─ core/
│  │  ├─ fluid.py
│  │  ├─ pipe.py
│  │  ├─ valve.py
│  │  ├─ pump.py
│  │  └─ network.py
│  ├─ solver/
│  │  ├─ friction.py
│  │  ├─ single_loop_solver.py
│  │  └─ errors.py
│  └─ ui/
│     ├─ main_window.py
│     ├─ canvas.py
│     └─ property_panel.py
└─ examples/
   └─ run_basic_case.py
```

## 1차 MVP 계산 컨셉

현재 버전은 가장 단순한 형태입니다.

```text
Reservoir → Pump → Pipe → Valve → Pipe → Outlet
```

펌프 곡선과 시스템 저항곡선의 교점을 찾아 운전점을 계산합니다.

```text
펌프 양정 = 배관 손실수두 + 밸브 손실수두 + 고저차
```

## 다음 개발 단계

1. UI 캔버스에서 실제 배관/밸브/펌프를 아이콘으로 배치
2. 노드-엣지 기반 네트워크 모델로 확장
3. 병렬 배관 및 분기 배관 해석
4. 밸브 개도율 슬라이더 실시간 반영
5. 펌프 인버터 주파수 변화 반영
6. 기존 운전점 기반 시스템 저항 보정
