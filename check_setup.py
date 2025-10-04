"""
Setup Diagnostic Tool
Run this to check what's working and what's not
"""

import sys
import os
from pathlib import Path

print("=" * 70)
print("AI COMPANY ENVIRONMENT - SETUP DIAGNOSTIC")
print("=" * 70)
print()

issues = []
warnings = []

# Check 1: Python Version
print("1. Checking Python version...")
version = sys.version_info
if version.major == 3 and version.minor >= 11:
    print(f"   ✓ Python {version.major}.{version.minor}.{version.micro} [OK]")
else:
    print(f"   ✗ Python {version.major}.{version.minor}.{version.micro} [TOO OLD]")
    issues.append("Python 3.11+ required")
print()

# Check 2: Virtual Environment
print("2. Checking virtual environment...")
in_venv = hasattr(sys, 'real_prefix') or (
    hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix
)
if in_venv:
    print(f"   ✓ Virtual environment active: {sys.prefix}")
else:
    print(f"   ✗ Virtual environment NOT active")
    warnings.append("Virtual environment not activated")
print()

# Check 3: Required Directories
print("3. Checking directory structure...")
required_dirs = ['logs', 'artifacts', 'config', 'data']
for dir_name in required_dirs:
    if Path(dir_name).exists():
        print(f"   ✓ {dir_name}/")
    else:
        print(f"   ✗ {dir_name}/ [MISSING]")
        issues.append(f"Directory '{dir_name}' not found")
print()

# Check 4: Required Python Files
print("4. Checking required Python files...")
required_files = [
    'environment_core.py',
    'shared_memory.py',
    'communication_bus.py',
    'artifact_store.py',
    'orchestrator.py',
    'security_manager.py',
    'monitoring.py'
]

missing_files = []
for file_name in required_files:
    if Path(file_name).exists():
        print(f"   ✓ {file_name}")
    else:
        print(f"   ✗ {file_name} [MISSING]")
        missing_files.append(file_name)
        issues.append(f"File '{file_name}' not found")
print()

# Check 5: Dependencies
print("5. Checking installed dependencies...")
dependencies = {
    'asyncpg': 'asyncpg',
    'redis': 'redis',
    'fastapi': 'fastapi',
    'pydantic': 'pydantic',
}

for package_name, import_name in dependencies.items():
    try:
        __import__(import_name)
        print(f"   ✓ {package_name}")
    except ImportError:
        print(f"   ✗ {package_name} [NOT INSTALLED]")
        issues.append(f"Package '{package_name}' not installed")
print()

# Check 6: PostgreSQL Connection
print("6. Checking PostgreSQL connection...")
try:
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(2)
    result = sock.connect_ex(('localhost', 5432))
    sock.close()
    
    if result == 0:
        print("   ✓ PostgreSQL port 5432 is accessible")
    else:
        print("   ✗ Cannot connect to PostgreSQL on port 5432")
        warnings.append("PostgreSQL not running or not accessible")
except Exception as e:
    print(f"   ✗ Error checking PostgreSQL: {e}")
    warnings.append("PostgreSQL check failed")
print()

# Check 7: Redis Connection
print("7. Checking Redis connection...")
try:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(2)
    result = sock.connect_ex(('localhost', 6379))
    sock.close()
    
    if result == 0:
        print("   ✓ Redis port 6379 is accessible")
    else:
        print("   ✗ Cannot connect to Redis on port 6379")
        warnings.append("Redis not running or not accessible")
except Exception as e:
    print(f"   ✗ Error checking Redis: {e}")
    warnings.append("Redis check failed")
print()

# Check 8: Configuration Files
print("8. Checking configuration files...")
config_files = ['config/config.yaml', '.env', 'requirements.txt']
for file_name in config_files:
    if Path(file_name).exists():
        print(f"   ✓ {file_name}")
    else:
        print(f"   ✗ {file_name} [MISSING]")
        warnings.append(f"Config file '{file_name}' not found")
print()

# Summary
print("=" * 70)
print("DIAGNOSTIC SUMMARY")
print("=" * 70)
print()

if not issues and not warnings:
    print("✓✓✓ ALL CHECKS PASSED! ✓✓✓")
    print()
    print("Your setup is complete. You can now run:")
    print("  python test_environment.py")
    print()
else:
    if issues:
        print(f"✗ CRITICAL ISSUES ({len(issues)}):")
        for issue in issues:
            print(f"  - {issue}")
        print()
    
    if warnings:
        print(f"⚠ WARNINGS ({len(warnings)}):")
        for warning in warnings:
            print(f"  - {warning}")
        print()
    
    print("=" * 70)
    print("RECOMMENDED ACTIONS:")
    print("=" * 70)
    print()
    
    if missing_files:
        print("1. COPY MISSING PYTHON FILES:")
        print("   These files need to be copied from Claude artifacts:")
        for f in missing_files:
            print(f"   - {f}")
        print()
    
    if not in_venv:
        print("2. ACTIVATE VIRTUAL ENVIRONMENT:")
        print("   Windows: venv\\Scripts\\activate.bat")
        print("   Mac/Linux: source venv/bin/activate")
        print()
    
    if any('not installed' in i.lower() for i in issues):
        print("3. INSTALL DEPENDENCIES:")
        print("   pip install -r requirements.txt")
        print()
    
    if any('postgresql' in w.lower() for w in warnings):
        print("4. START POSTGRESQL:")
        print("   Option A: docker-compose up -d")
        print("   Option B: Install PostgreSQL manually")
        print()
    
    if any('redis' in w.lower() for w in warnings):
        print("5. START REDIS:")
        print("   Option A: docker-compose up -d")
        print("   Option B: Install Redis manually")
        print()

print("=" * 70)
print()