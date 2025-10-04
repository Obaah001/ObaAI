echo off
REM AI Company Environment - Windows Setup Script

echo =========================================
echo AI Company Environment Setup (Windows)
echo =========================================
echo.

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.11+ from python.org
    pause
    exit /b 1
)

echo [OK] Python found
echo.

REM Check Python version
for /f "tokens=2" %%i in ('python --version') do set PYTHON_VERSION=%%i
echo Python version: %PYTHON_VERSION%
echo.

REM Create project directory
echo Creating directory structure...
if not exist ai_company_env mkdir ai_company_env
cd ai_company_env

if not exist logs mkdir logs
if not exist artifacts mkdir artifacts
if not exist config mkdir config
if not exist data mkdir data

echo [OK] Directory structure created
echo.

REM Create virtual environment
echo Creating Python virtual environment...
python -m venv venv
if errorlevel 1 (
    echo ERROR: Failed to create virtual environment
    pause
    exit /b 1
)

echo [OK] Virtual environment created
echo.

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Upgrade pip
echo Upgrading pip...
python -m pip install --upgrade pip >nul 2>&1
echo [OK] pip upgraded
echo.

REM Create requirements.txt
echo Creating requirements.txt...
(
echo asyncpg==0.29.0
echo redis==5.0.1
echo fastapi==0.104.1
echo uvicorn[standard]==0.24.0
echo numpy==1.26.2
echo pydantic==2.5.0
echo python-dotenv==1.0.0
echo PyYAML==6.0.1
echo structlog==23.2.0
echo cryptography==41.0.7
echo pytest==7.4.3
echo pytest-asyncio==0.21.1
) > requirements.txt

echo [OK] requirements.txt created
echo.

REM Install dependencies
echo Installing Python dependencies...
echo This may take a few minutes...
pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Failed to install dependencies
    pause
    exit /b 1
)

echo [OK] Dependencies installed
echo.

REM Check for Docker
echo Checking for Docker...
docker --version >nul 2>&1
if errorlevel 1 (
    echo WARNING: Docker not found
    echo.
    echo You have two options:
    echo 1. Install Docker Desktop from docker.com
    echo 2. Install PostgreSQL and Redis manually:
    echo    - PostgreSQL 16+: https://www.postgresql.org/download/windows/
    echo    - Redis: https://redis.io/docs/getting-started/installation/install-redis-on-windows/
    echo.
    set USE_DOCKER=false
) else (
    echo [OK] Docker found
    set USE_DOCKER=true
)
echo.

REM Create docker-compose.yml
if "%USE_DOCKER%"=="true" (
    echo Creating docker-compose.yml...
    (
echo version: '3.8'
echo.
echo services:
echo   postgres:
echo     image: pgvector/pgvector:pg16
echo     environment:
echo       POSTGRES_DB: ai_company
echo       POSTGRES_USER: postgres
echo       POSTGRES_PASSWORD: postgres
echo     ports:
echo       - "5432:5432"
echo     volumes:
echo       - postgres_data:/var/lib/postgresql/data
echo     healthcheck:
echo       test: ["CMD-SHELL", "pg_isready -U postgres"]
echo       interval: 5s
echo       timeout: 5s
echo       retries: 5
echo.
echo   redis:
echo     image: redis:7-alpine
echo     ports:
echo       - "6379:6379"
echo     volumes:
echo       - redis_data:/data
echo     healthcheck:
echo       test: ["CMD", "redis-cli", "ping"]
echo       interval: 5s
echo       timeout: 3s
echo       retries: 5
echo.
echo volumes:
echo   postgres_data:
echo   redis_data:
    ) > docker-compose.yml
    
    echo [OK] docker-compose.yml created
    echo.
    
    echo Starting Docker services...
    docker-compose up -d
    if errorlevel 1 (
        echo ERROR: Failed to start Docker services
        echo Make sure Docker Desktop is running
        pause
        exit /b 1
    )
    
    echo [OK] Docker services started
    echo Waiting for services to be ready...
    timeout /t 10 /nobreak >nul
    echo.
)

REM Create configuration file
echo Creating configuration file...
(
echo environment:
echo   name: "AI Company Environment"
echo   version: "1.0.0"
echo.
echo database:
echo   postgres:
echo     host: "localhost"
echo     port: 5432
echo     database: "ai_company"
echo     user: "postgres"
echo     password: "postgres"
echo.
echo   redis:
echo     host: "localhost"
echo     port: 6379
echo     db: 0
echo.
echo storage:
echo   artifact_path: "./artifacts"
echo.
echo performance:
echo   max_concurrent_tasks: 100
echo   task_timeout_seconds: 300
echo   cache_ttl_seconds: 300
echo.
echo security:
echo   encryption_enabled: true
echo   audit_logging_enabled: true
echo.
echo monitoring:
echo   metrics_enabled: true
echo   health_check_interval_seconds: 30
) > config\config.yaml

echo [OK] Configuration file created
echo.

REM Create .env file
echo Creating .env file...
(
echo # AI Company Environment Variables
echo ENVIRONMENT=development
echo LOG_LEVEL=INFO
echo.
echo # Database
echo POSTGRES_HOST=localhost
echo POSTGRES_PORT=5432
echo POSTGRES_DB=ai_company
echo POSTGRES_USER=postgres
echo POSTGRES_PASSWORD=postgres
echo.
echo # Redis
echo REDIS_HOST=localhost
echo REDIS_PORT=6379
echo REDIS_DB=0
echo.
echo # Security
echo SECRET_KEY=change_this_in_production
) > .env

echo [OK] .env file created
echo.

REM Create README
echo Creating README...
(
echo # AI Company Environment
echo.
echo Production-grade environment for AI-native organizations.
echo.
echo ## Quick Start
echo.
echo 1. **Activate virtual environment:**
echo    ```
echo    venv\Scripts\activate.bat
echo    ```
echo.
echo 2. **Start services ^(if using Docker^):**
echo    ```
echo    docker-compose up -d
echo    ```
echo.
echo 3. **Run tests:**
echo    ```
echo    python test_environment.py
echo    ```
echo.
echo 4. **Start environment:**
echo    ```
echo    python run.py
echo    ```
echo.
echo ## Architecture
echo.
echo 6-layer production architecture:
echo - **Shared Memory:** PostgreSQL + pgvector + Redis
echo - **Communication:** Message bus + RPC
echo - **Artifacts:** Content-addressed storage
echo - **Orchestration:** The Brain ^(task routing ^& workflows^)
echo - **Security:** Authentication + Authorization + Audit
echo - **Monitoring:** Metrics + Health checks + Tracing
echo.
echo ## Next Steps
echo.
echo 1. Copy all Python files to this directory
echo 2. Run tests: `python test_environment.py`
echo 3. Start environment: `python run.py`
echo 4. Build your first specialist node!
) > README.md

echo [OK] README created
echo.

REM Final summary
echo =========================================
echo Setup Complete!
echo =========================================
echo.
echo Next steps:
echo.
echo 1. Copy all Python files to this directory:
echo    - environment_core.py
echo    - shared_memory.py
echo    - communication_bus.py
echo    - artifact_store.py
echo    - orchestrator.py
echo    - security_manager.py
echo    - monitoring.py
echo.
echo 2. Activate virtual environment:
echo    venv\Scripts\activate.bat
echo.
if "%USE_DOCKER%"=="true" (
    echo 3. Services are running in Docker
    echo    - PostgreSQL: localhost:5432
    echo    - Redis: localhost:6379
    echo.
)
echo 4. Run tests:
echo    python test_environment.py
echo.
echo 5. Start environment:
echo    python run.py
echo.
echo For more information, see README.md
echo.