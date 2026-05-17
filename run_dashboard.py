import sys
import os
from pathlib import Path

# src 폴더를 파이썬 경로에 추가하여 모듈을 찾을 수 있게 함
src_path = str(Path(__file__).parent / "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

try:
    # 대시보드 모듈 임포트 및 실행
    from supply_chain_circuit_finder.dashboard import main
    if __name__ == "__main__":
        print("========================================")
        print(" 공급망 회로 분석 대시보드를 시작합니다")
        print(" 접속 주소: http://127.0.0.1:8502")
        print(" 종료하려면 Ctrl+C를 누르세요")
        print("========================================")
        main()
except ImportError as e:
    print(f"에러: 필요한 모듈을 불러오지 못했습니다. ({e})")
    print("먼저 가상환경(.venv)을 활성화하거나 패키지를 설치해야 합니다.")
    print("명령어: .\\.venv\\Scripts\\python.exe -m pip install -e .")
