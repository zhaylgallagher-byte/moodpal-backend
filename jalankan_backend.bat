@echo off
title MoodPal Backend Server
cd /d D:\MoodPal\moodpal-backend
echo ==============================================
echo   MENYALAKAN SERVER BACKEND MOODPAL (FASTAPI)
echo ==============================================
echo Server berjalan di: http://192.168.1.16:8000
echo Jendela hitam ini JANGAN DITUTUP selama aplikasi dipakai!
echo.
C:\Users\ACER\AppData\Local\Programs\Python\Python313\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
pause
