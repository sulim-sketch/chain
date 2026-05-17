# 공급망회로찾기 CORE16 Fullstack Boilerplate

Next.js 14(App Router) + FastAPI + PostgreSQL을 분리된 모노레포 구조로 구성한 CORE16 기술스택 기본 프로젝트입니다. Docker Compose 한 번으로 프론트엔드, 백엔드, 데이터베이스를 함께 실행할 수 있습니다.

## 기술 스택

- Frontend: Next.js 14, TypeScript, Tailwind CSS, Shadcn-style UI, Axios, React Query
- Backend: FastAPI, Python 3.11, Pydantic v2, SQLAlchemy 2.0
- Database: PostgreSQL 16
- DevOps: Docker Compose, optional Nginx reverse proxy

## 프로젝트 구조

```text
Supply_Chain_Circuit_Finder/
├── frontend/              # Next.js 애플리케이션
├── backend/               # FastAPI 애플리케이션
├── infra/nginx/           # 선택형 reverse proxy 설정
├── docker-compose.yml     # 전체 컨테이너 관리
├── .env.example           # 환경 변수 예시
└── src/                   # 기존 공급망 회로 분석 Python 패키지
```

## 빠른 시작

1. 환경 변수 파일을 만듭니다.

```powershell
Copy-Item .env.example .env
```

2. 전체 스택을 실행합니다.

```powershell
docker-compose up --build
```

3. 브라우저에서 확인합니다.

- Frontend: `http://localhost:3000`
- Backend Health: `http://localhost:8000/api/health`
- Backend Docs: `http://localhost:8000/docs`

## API 예시

Backend는 다음 엔드포인트를 제공합니다.

- `GET /api/health`: API 및 DB 연결 상태 확인
- `GET /api/items`: 샘플 Item 목록 조회
- `POST /api/items`: 샘플 Item 생성
- `GET /api/items/{item_id}`: 단건 조회
- `PATCH /api/items/{item_id}`: 단건 수정
- `DELETE /api/items/{item_id}`: 단건 삭제

Frontend의 `src/app/page.tsx`는 React Query로 `/api/health`, `/api/items`를 호출하고, 버튼으로 샘플 Item을 생성합니다.

## 환경 변수

모든 환경 변수는 `.env.example`에 정리되어 있습니다.

```env
POSTGRES_USER=core16
POSTGRES_PASSWORD=core16
POSTGRES_DB=core16_supply_chain
DATABASE_URL=postgresql+psycopg://core16:core16@db:5432/core16_supply_chain
BACKEND_CORS_ORIGINS=["http://localhost:3000","http://frontend:3000"]
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## 선택형 Nginx 실행

Nginx reverse proxy까지 함께 띄우려면 profile을 지정합니다.

```powershell
docker-compose --profile proxy up --build
```

Proxy 주소는 `http://localhost:8080`입니다.

## 로컬 개발

Backend만 로컬에서 실행하려면:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Frontend만 로컬에서 실행하려면:

```powershell
cd frontend
npm install
npm run dev
```

## 기존 공급망 회로 분석 CLI

기존 Python 분석 파이프라인은 유지되어 있습니다.

```powershell
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe -m supply_chain_circuit_finder.main --fetch-prices
```

기존 Flask 분석 대시보드도 필요하면 계속 사용할 수 있습니다.

```powershell
.\scripts\dashboard.ps1
```

기본 주소는 `http://127.0.0.1:8502`입니다.

## 품질 원칙

- 파일 상단에 역할 주석을 둡니다.
- Backend DB 연결은 FastAPI DI 패턴으로 주입합니다.
- Backend 예외는 글로벌 핸들러에서 `{ error: { code, message, detail } }` 형태로 통일합니다.
- Frontend Axios interceptor는 서버 에러 메시지를 사용자가 읽기 쉬운 `Error.message`로 변환합니다.
