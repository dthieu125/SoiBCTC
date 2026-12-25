@echo off
rem Cài thư viện lần đầu (nếu cần) rồi mở ứng dụng phân tích báo cáo tài chính.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -m venv .venv || python -m venv .venv
)
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
".venv\Scripts\python.exe" -m streamlit run app.py
