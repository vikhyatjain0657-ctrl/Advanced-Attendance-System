#!/usr/bin/env python3

"""

Smart Attendance System Launcher

Run this script to start the attendance system.

"""

import sys
from pathlib import Path

def check_dependencies():
    """Check if required dependencies are installed"""
    required_packages = [
        'fastapi', 'uvicorn', 'cv2', 'face_recognition',
        'numpy', 'PIL'
    ]
    missing_packages = []
    for package in required_packages:
        try:
            if package == 'cv2':
                import cv2
            elif package == 'PIL':
                from PIL import Image
            else:
                __import__(package)
            print(f"✅ {package} - OK")
        except ImportError:
            print(f"❌ {package} - Missing")
            missing_packages.append(package)
    if missing_packages:
        print(f"\n⚠️ Missing packages: {', '.join(missing_packages)}")
        print("Please install requirements: pip install -r requirements.txt")
        return False
    return True

def check_directories():
    """Create necessary directories if they don't exist"""
    directories = ['known_faces', 'attendance_logs', 'static']
    for directory in directories:
        Path(directory).mkdir(exist_ok=True)
        print(f"✅ Directory '{directory}' ready")

def main():
    """Main launcher function"""
    print("🚀 Smart Attendance System Launcher")
    print("=" * 40)

    # Check dependencies
    print("\n📦 Checking dependencies...")
    if not check_dependencies():
        sys.exit(1)

    # Check directories
    print("\n📁 Checking directories...")
    check_directories()

    # Check for face images
    known_faces_dir = Path('known_faces')
    face_images = list(known_faces_dir.glob('*.jpg')) + list(known_faces_dir.glob('*.png'))
    if not face_images:
        print("\n⚠️ No face images found in 'known_faces' directory.")
        print("Please add face images (JPG/PNG) to enable recognition.")
    else:
        print(f"\n👥 Found {len(face_images)} face images")

    # Start the server
    print("\n🎬 Starting Smart Attendance System...")
    print("🌐 Web interface will be available at: http://127.0.0.1:8000")
    print("\n📝 Press Ctrl+C to stop the system")
    print("=" * 40)

    try:
        import uvicorn
        # Pass the app as an import string to enable reload functionality
        uvicorn.run("enhanced_backend:app", host="127.0.0.1", port=8000, reload=True)
    except KeyboardInterrupt:
        print("\n\n🛑 System stopped by user")
    except ImportError:
        print("\n❌ Error: enhanced_backend.py not found")
        print("Please ensure all system files are in the current directory")
    except Exception as e:
        print(f"\n❌ Error starting system: {str(e)}")

if __name__ == "__main__":
    main()
