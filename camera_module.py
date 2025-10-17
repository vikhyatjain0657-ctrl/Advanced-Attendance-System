import cv2
import face_recognition
import numpy as np
import csv
import datetime
import threading
import time
import pickle
import glob
from pathlib import Path

class CameraManager:
    def __init__(self, known_dir, logs_dir, log_callback=None):
        self.known_dir = Path(known_dir)
        self.logs_dir = Path(logs_dir)
        self.log_callback = log_callback
        self.logs_dir.mkdir(exist_ok=True)
        self.known_dir.mkdir(exist_ok=True)
        self.enc_file = self.known_dir / "encodings.pkl"
        self.known_encodings, self.known_names = self.load_known_faces()
        self.present = set()
        self.absent = set()
        self.attendance_counters = {}
        self.exit_mode = False
        self.stop_flag = False
        self.thread = None
        self.log_callback = log_callback
        self.cap = None
        self.last_frame = None

        self.recognition_threshold = 0.5
        self.detection_confidence = 3

        self.frame_skip = 1  # Process every frame for zero lag
        self.frame_counter = 0

    def load_known_faces(self):
        try:
            if self.enc_file.exists():
                self.log("Loading known faces from cache...")
                with open(self.enc_file, "rb") as f:
                    data = pickle.load(f)
                    if isinstance(data, tuple) and len(data) == 2:
                        encodings, names = data
                        encodings = [e for e in encodings if isinstance(e, np.ndarray) and e.size > 0]
                        self.log(f"Loaded {len(encodings)} known faces from cache")
                        return encodings, names
            return self.scan_known_faces_directory()
        except Exception as e:
            self.log(f"Error loading known faces: {str(e)}")
            return self.scan_known_faces_directory()

    def scan_known_faces_directory(self):
        try:
            self.log("Scanning known faces directory...")
            encodings, names = [], []
            extensions = ['*.jpg', '*.jpeg', '*.png', '*.bmp', '*.tiff']
            image_files = []
            for ext in extensions:
                image_files.extend(glob.glob(str(self.known_dir / ext)))
                image_files.extend(glob.glob(str(self.known_dir / ext.upper())))
            self.log(f"Found {len(image_files)} image files")
            for image_path in image_files:
                try:
                    img = face_recognition.load_image_file(image_path)
                    face_encodings = face_recognition.face_encodings(img)
                    if face_encodings:
                        encodings.append(face_encodings[0])
                        name = Path(image_path).stem
                        names.append(name)
                        self.log(f"Processed face: {name}")
                    else:
                        self.log(f"No face found in {Path(image_path).name}")
                except Exception as e:
                    self.log(f"Error processing {Path(image_path).name}: {str(e)}")
                    continue
            if encodings:
                try:
                    with open(self.enc_file, "wb") as f:
                        pickle.dump((encodings, names), f)
                    self.log(f"Saved {len(encodings)} face encodings to cache")
                except Exception as e:
                    self.log(f"Failed to save encodings cache: {str(e)}")
            return encodings, names
        except Exception as e:
            self.log(f"Error scanning faces directory: {str(e)}")
            return [], []

    def log(self, msg: str):
        if self.log_callback:
            self.log_callback(msg)
        else:
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"[{timestamp}] {msg}")

    def start(self):
        if self.thread and self.thread.is_alive():
            self.log("Camera is already running")
            return False
        if not self.known_encodings:
            self.log("WARNING: No known faces loaded. Please add face images to the known_faces directory.")
        self.stop_flag = False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.log("Camera thread started successfully")
        return True

    def stop(self):
        self.stop_flag = True
        if self.cap:
            try:
                self.cap.release()
                self.log("Camera released successfully")
            except Exception as e:
                self.log(f"Error releasing camera: {str(e)}")
            finally:
                self.cap = None
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2.0)
        self.log("Camera system stopped")

    def _run(self):
        try:
            self.cap = cv2.VideoCapture(0)
            if not self.cap.isOpened():
                self.log("[ERROR] Cannot open camera. Please check if camera is connected.")
                return
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.cap.set(cv2.CAP_PROP_FPS, 30)
            self.log("Camera initialized successfully at 640x480, 30 FPS")
            csv_path = self._get_csv_path()
            self._initialize_csv(csv_path)
            while not self.stop_flag:
                start = time.time()
                ret, frame = self.cap.read()
                if not ret:
                    self.log("Failed to read frame from camera")
                    continue
                self.last_frame = frame.copy()
                self.frame_counter += 1
                if self.frame_counter % self.frame_skip != 0:
                    continue  # No sleep, process all frames
                self._process_frame(frame, csv_path)
                duration = time.time() - start
                self.log(f"Processed frame in {duration:.3f} seconds")
        except Exception as e:
            self.log(f"Critical error in camera thread: {str(e)}")
        finally:
            if self.cap:
                self.cap.release()
                self.cap = None
            self.log("Camera thread finished")

    def _process_frame(self, frame, csv_path):
        try:
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            face_locations = face_recognition.face_locations(rgb_frame, model="hog")
            if not face_locations:
                return
            face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)
            if not face_encodings:
                return
            if not self.exit_mode:
                self._mark_present(face_encodings, csv_path)
            else:
                self._mark_absent(face_encodings, csv_path)
        except Exception as e:
            self.log(f"Error processing frame: {str(e)}")

    def _get_csv_path(self):
        today = datetime.date.today()
        return self.logs_dir / f"attendance_{today}.csv"

    def _initialize_csv(self, csv_path):
        if not csv_path.exists():
            try:
                with open(csv_path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(["name", "status", "timestamp"])
                self.log(f"Created new attendance log: {csv_path.name}")
            except Exception as e:
                self.log(f"Error creating CSV file: {str(e)}")

    def _log_to_csv(self, csv_path, name, status, timestamp):
        try:
            with open(csv_path, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([name, status, timestamp])
        except Exception as e:
            self.log(f"Error writing to CSV: {str(e)}")

    def _mark_present(self, face_encodings, csv_path):
        for face_encoding in face_encodings:
            name = self._identify_face(face_encoding)
            if name != "UNKNOWN":
                self.attendance_counters[name] = self.attendance_counters.get(name, 0) + 1
                if self.attendance_counters[name] >= self.detection_confidence and name not in self.present:
                    self.present.add(name)
                    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    self._log_to_csv(csv_path, name, "Present", timestamp)
                    self.log(f"[Present] {name} at {timestamp}")

    def _mark_absent(self, face_encodings, csv_path):
        for face_encoding in face_encodings:
            name = self._identify_face(face_encoding)
            if name != "UNKNOWN" and name in self.present and name not in self.absent:
                self.present.remove(name)
                self.absent.add(name)
                timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self._log_to_csv(csv_path, name, "Absent", timestamp)
                self.log(f"[Absent] {name} at {timestamp}")

    def _identify_face(self, face_encoding):
        if not self.known_encodings:
            return "UNKNOWN"
        try:
            matches = face_recognition.compare_faces(
                self.known_encodings,
                face_encoding,
                tolerance=self.recognition_threshold
            )
            face_distances = face_recognition.face_distance(self.known_encodings, face_encoding)
            if len(face_distances) > 0:
                best_match_index = np.argmin(face_distances)
                if matches[best_match_index]:
                    return self.known_names[best_match_index]
            return "UNKNOWN"
        except Exception as e:
            self.log(f"Error identifying face: {str(e)}")
            return "UNKNOWN"

    def get_frame(self):
        if self.last_frame is not None:
            try:
                # Disabled overlay to reduce encoding time for zero lag
                # frame_with_overlay = self._add_overlay_info(self.last_frame.copy())
                frame_with_overlay = self.last_frame
                ret, jpeg = cv2.imencode('.jpg', frame_with_overlay, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if ret:
                    return jpeg.tobytes()
            except Exception as e:
                self.log(f"Error encoding frame: {str(e)}")
        return None

    def _add_overlay_info(self, frame):
        try:
            mode_text = "EXIT MODE" if self.exit_mode else "ENTRY MODE"
            color = (0, 0, 255) if self.exit_mode else (0, 255, 0)
            cv2.putText(frame, mode_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                        1, color, 2, cv2.LINE_AA)
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cv2.putText(frame, timestamp, (10, frame.shape[0] - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            return frame
        except Exception as e:
            self.log(f"Error adding overlay: {str(e)}")
            return frame

    def take_snapshot(self):
        if self.last_frame is not None:
            try:
                timestamp = int(time.time())
                filename = f"snapshot_{timestamp}.jpg"
                snapshot_path = self.logs_dir / filename
                frame_with_overlay = self._add_overlay_info(self.last_frame.copy())
                success = cv2.imwrite(str(snapshot_path), frame_with_overlay)
                if success:
                    self.log(f"Snapshot saved: {filename}")
                    return snapshot_path
                else:
                    self.log("Failed to save snapshot")
                    return None
            except Exception as e:
                self.log(f"Error taking snapshot: {str(e)}")
                return None
        else:
            self.log("No frame available for snapshot")
            return None
