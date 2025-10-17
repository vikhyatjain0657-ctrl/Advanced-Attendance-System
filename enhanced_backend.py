from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import time
from pathlib import Path
from datetime import datetime
from camera_module import CameraManager

app = FastAPI(title="Smart Attendance System", version="2.0")

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global logs list
logs = []
system_stats = {
    "start_time": None,
    "total_detections": 0,
    "session_duration": 0
}

def add_log(message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] {message}"
    logs.append(log_entry)
    if len(logs) > 100:  # Keep last 100 logs
        logs.pop(0)

# Directories
BASE_DIR = Path(__file__).resolve().parent
KNOWN_DIR = BASE_DIR / "known_faces"
LOGS_DIR = BASE_DIR / "attendance_logs"
STATIC_DIR = BASE_DIR / "static"

# Create directories if they don't exist
KNOWN_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)
STATIC_DIR.mkdir(exist_ok=True)

# Camera Manager
cam_mgr = CameraManager(KNOWN_DIR, LOGS_DIR, log_callback=lambda msg: add_log(msg))

# Serve static files
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
async def read_root():
    """Serve the main application"""
    return FileResponse(STATIC_DIR / "index.html")

@app.post("/start")
def start_camera():
    """Start the camera system"""
    try:
        cam_mgr.start()
        system_stats["start_time"] = datetime.now()
        add_log("Camera system started successfully")
        return {
            "status": "started",
            "message": "Camera system is now running",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        add_log(f"Error starting camera: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start camera: {str(e)}")

@app.post("/stop")
def stop_camera():
    """Stop the camera system"""
    try:
        cam_mgr.stop()
        if system_stats["start_time"]:
            duration = datetime.now() - system_stats["start_time"]
            system_stats["session_duration"] = duration.total_seconds()
        add_log("Camera system stopped")
        return {
            "status": "stopped",
            "message": "Camera system has been stopped",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        add_log(f"Error stopping camera: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to stop camera: {str(e)}")

@app.post("/toggle_exit")
def toggle_exit():
    """Toggle exit mode on/off"""
    try:
        cam_mgr.exit_mode = not cam_mgr.exit_mode
        state = "Exit Mode ON" if cam_mgr.exit_mode else "Exit Mode OFF"
        add_log(state)
        return {
            "status": state,
            "exit_mode": cam_mgr.exit_mode,
            "message": f"System is now in {'exit' if cam_mgr.exit_mode else 'entry'} mode",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        add_log(f"Error toggling exit mode: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to toggle exit mode: {str(e)}")

@app.post("/complete_exit")
def complete_exit():
    """Stop system and reset all attendance data"""
    try:
        cam_mgr.stop()
        cam_mgr.present.clear()
        cam_mgr.absent.clear()
        cam_mgr.attendance_counters.clear()
        system_stats["start_time"] = None
        system_stats["total_detections"] = 0
        system_stats["session_duration"] = 0
        add_log("System completely stopped and all data reset")
        return {
            "status": "complete_exit",
            "message": "System has been completely reset",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        add_log(f"Error during complete exit: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to complete exit: {str(e)}")

@app.get("/attendance")
def get_attendance():
    """Get current attendance status"""
    try:
        present_list = list(cam_mgr.present)
        absent_list = list(cam_mgr.absent)
        total_registered = len(cam_mgr.known_names) if cam_mgr.known_names else 0
        present_count = len(present_list)
        absent_count = len(absent_list)
        if total_registered > 0:
            attendance_rate = round((present_count / total_registered) * 100, 1)
        else:
            attendance_rate = 0.0
        return {
            "present": present_list,
            "absent": absent_list,
            "statistics": {
                "total_registered": total_registered,
                "present_count": present_count,
                "absent_count": absent_count,
                "attendance_rate": f"{attendance_rate}%"
            },
            "system_status": {
                "is_running": not cam_mgr.stop_flag if cam_mgr.thread else False,
                "exit_mode": cam_mgr.exit_mode,
                "session_duration": system_stats.get("session_duration", 0)
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        add_log(f"Error getting attendance: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get attendance: {str(e)}")

@app.post("/snapshot")
def take_snapshot():
    """Take a snapshot of current video feed"""
    try:
        snap_path = cam_mgr.take_snapshot()
        if snap_path:
            add_log(f"Snapshot saved: {snap_path.name}")
            return {
                "status": "success",
                "snapshot_path": str(snap_path),
                "filename": snap_path.name,
                "message": "Snapshot captured successfully",
                "timestamp": datetime.now().isoformat()
            }
        else:
            add_log("Failed to capture snapshot - no video feed available")
            return {
                "status": "error",
                "message": "No video feed available for snapshot",
                "timestamp": datetime.now().isoformat()
            }
    except Exception as e:
        add_log(f"Error taking snapshot: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to take snapshot: {str(e)}")

@app.get("/logs")
def get_logs():
    """Get system logs"""
    try:
        return {
            "logs": logs,
            "count": len(logs),
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get logs: {str(e)}")

@app.get("/video_feed")
def video_feed():
    """Stream video feed"""
    def gen():
        while True:
            try:
                frame = cam_mgr.get_frame()
                if frame:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
                time.sleep(0.03)  # ~30 FPS
            except Exception as e:
                add_log(f"Video feed error: {str(e)}")
                break
    return StreamingResponse(gen(), media_type='multipart/x-mixed-replace; boundary=frame')

if __name__ == "__main__":
    import uvicorn
    # Use import string for reload functionality
    uvicorn.run("enhanced_backend:app", host="127.0.0.1", port=8000, reload=True)

