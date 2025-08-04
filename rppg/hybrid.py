from flask import Flask, render_template, jsonify, request
from flask_cors import CORS
import numpy as np
import cv2
import base64
import time
from scipy.signal import butter, filtfilt, find_peaks
import threading
import sqlite3
from datetime import datetime
import math
from scipy.ndimage import gaussian_filter1d

app = Flask(__name__)
CORS(app)

# Database untuk menyimpan data dari Pi
def init_db():
    conn = sqlite3.connect('pi_data.db')
    c = conn.cursor()
    

    
    # Buat tabel devices
    c.execute('''CREATE TABLE IF NOT EXISTS devices
                 (id TEXT PRIMARY KEY,
                  name TEXT,
                  location TEXT,
                  description TEXT,
                  api_endpoint TEXT)''')
    
    # BUAT TABEL measurements YANG HILANG
    c.execute('''CREATE TABLE IF NOT EXISTS measurements
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  device_id TEXT,
                  bpm REAL,
                  respiration REAL,
                  signal_quality REAL,
                  timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    
    conn.commit()
    conn.close()

init_db()

# Endpoint untuk mendapatkan daftar perangkat
@app.route('/api/devices', methods=['GET'])
def get_devices():
    try:
        conn = sqlite3.connect('pi_data.db')
        c = conn.cursor()
        c.execute("SELECT * FROM devices")
        devices = c.fetchall()
        conn.close()
        
        devices_list = []
        for device in devices:
            devices_list.append({
                'id': device[0],
                'name': device[1],
                'location': device[2],
                'description': device[3],
                'api_endpoint': device[4]
            })
            
        return jsonify(devices_list)
        
    except Exception as e:
        return jsonify({'error': str(e)})

# Endpoint untuk menambahkan perangkat baru
@app.route('/api/devices', methods=['POST'])
def add_device():
    try:
        data = request.json
        conn = sqlite3.connect('pi_data.db')
        c = conn.cursor()
        
        c.execute("INSERT INTO devices (id, name, location, description, api_endpoint) VALUES (?, ?, ?, ?, ?)",
                  (data['id'], data['name'], data['location'], data.get('description', ''), data['api_endpoint']))
        
        conn.commit()
        conn.close()
        return jsonify({'status': 'success'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 400

# Endpoint untuk mendapatkan data perangkat
@app.route('/api/device/<device_id>', methods=['GET'])
def get_device_data(device_id):
    try:
        # 1. Dapatkan informasi perangkat
        conn = sqlite3.connect('pi_data.db')
        c = conn.cursor()
        c.execute("SELECT * FROM devices WHERE id = ?", (device_id,))
        device = c.fetchone()
        
        if not device:
            return jsonify({'error': 'Device not found'}), 404
        
        # 2. Dapatkan data terbaru
        c.execute("SELECT * FROM measurements WHERE device_id = ? ORDER BY timestamp DESC LIMIT 1", (device_id,))
        latest = c.fetchone()
        
        # 3. Dapatkan riwayat (10 data terakhir)
        c.execute("SELECT * FROM measurements WHERE device_id = ? ORDER BY timestamp DESC LIMIT 10", (device_id,))
        history = c.fetchall()
        
        conn.close()
        
        # Format data
        device_data = {
            'device': {
                'id': device[0],
                'name': device[1],
                'location': device[2],
                'api_endpoint': device[4]
            },
            'current': {
                'bpm': latest[2] if latest else 0,
                'respiration': latest[3] if latest else 0,
                'signal_quality': latest[4] if latest else 0,
                'timestamp': latest[5] if latest else ''
            },
            'history': []
        }
        
        for row in history:
            device_data['history'].append({
                'bpm': row[2],
                'respiration': row[3],
                'signal_quality': row[4],
                'timestamp': row[5]
            })
        
        return jsonify(device_data)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# Inisialisasi rPPG Processor untuk mode webcam
class rPPGProcessor:
    def apply_evm_to_roi(self, roi_sequence, alpha=20, freq_low=0.7, freq_high=4.0):
        """
        EVM pada ROI: hanya digunakan untuk memperkuat sinyal fluktuasi mikro
        roi_sequence: np.array shape (T, H, W, 3)
        return: sinyal yang diperkuat
        """
        if len(roi_sequence) < 30:
            return None
    
        # Rata-rata warna per frame (r, g, b)
        mean_rgb = np.mean(roi_sequence.reshape(roi_sequence.shape[0], -1, 3), axis=1)
    
        # Detrend
        detrended = mean_rgb - gaussian_filter1d(mean_rgb, sigma=1, axis=0)
    
        # Apply amplification
        amplified = detrended * alpha
        return amplified

    def extract_chrom(self, rgb_buffer):
        """
        Implementasi metode CHROM (Verkruysse et al. 2008) untuk ekstraksi sinyal
        Input: list RGB (shape: [N, 3])
        Output: sinyal 1D
        """
        if len(rgb_buffer) < 30:
            return []

        rgb = np.array(rgb_buffer)
        mean_rgb = np.mean(rgb, axis=0)
        normalized = rgb / mean_rgb

        X = 3 * normalized[:, 0] - 2 * normalized[:, 1]
        Y = 1.5 * normalized[:, 0] + normalized[:, 1] - 1.5 * normalized[:, 2]
        chrom_signal = X / Y
        chrom_signal = self.detrend_signal(chrom_signal)
        return chrom_signal

    def __init__(self, buffer_size=150, fps=30):
        self.buffer_size = buffer_size
        self.fps = fps
        self.signal_buffer = []
        self.timestamps = []
        self.bpm = 0
        self.respiration = 0
        self.signal_quality = 0
        self.face_detected = False
        self.last_face_time = time.time()
        
        self.rgb_buffer = []
        self.roi_sequence = []  # untuk EVM

        # Load face detector
        self.face_cascade = self.load_face_cascade()
        
        # Signal processing parameters
        self.roi_size = 30
        self.low_cutoff = 0.67  # Hz (40 bpm)
        self.high_cutoff = 3.0  # Hz (180 bpm)
        self.resp_low_cutoff = 0.1  # Hz (6 bpm)
        self.resp_high_cutoff = 0.4  
        
    def load_face_cascade(self):
        """Load face detection classifier"""
        cascade_paths = [
            cv2.data.haarcascades + 'haarcascade_frontalface_default.xml',
            '/usr/share/opencv/haarcascades/haarcascade_frontalface_default.xml',
            '/usr/local/share/opencv4/haarcascades/haarcascade_frontalface_default.xml'
        ]
        
        for path in cascade_paths:
            try:
                cascade = cv2.CascadeClassifier(path)
                if cascade.empty():
                    continue
                return cascade
            except:
                continue
        
        raise FileNotFoundError("Could not find Haar Cascade file")
    
    def reset(self):
        self.signal_buffer = []
        self.timestamps = []
        self.bpm = 0
        self.respiration = 0
        self.signal_quality = 0
        self.face_detected = False
        self.rgb_buffer = []
        self.roi_sequence = []

    def get_face_roi(self, frame, face):
        """Get cheek regions from detected face"""
        x, y, w, h = face
        
        # Left cheek ROI
        left_x = x + int(w * 0.25) - self.roi_size // 2
        left_y = y + int(h * 0.6)
        
        # Right cheek ROI
        right_x = x + int(w * 0.75) - self.roi_size // 2
        right_y = y + int(h * 0.6)
        
        # Validate positions
        valid = (
            left_x >= 0 and left_y >= 0 and
            right_x >= 0 and right_y >= 0 and
            left_x + self.roi_size < frame.shape[1] and
            left_y + self.roi_size < frame.shape[0] and
            right_x + self.roi_size < frame.shape[1] and
            right_y + self.roi_size < frame.shape[0]
        )
        
        if not valid:
            return None, None
            
        left_roi = frame[left_y:left_y+self.roi_size, left_x:left_x+self.roi_size]
        right_roi = frame[right_y:right_y+self.roi_size, right_x:right_x+self.roi_size]
        
        return left_roi, right_roi
    
    def moving_average(self, data, window_size=5):
        """Moving average filter"""
        if len(data) < window_size:
            return data
        window = np.ones(window_size) / window_size
        return np.convolve(data, window, 'valid')

    
    def butterworth_filter(self, data, cutoff, filter_type='low'):
        """Butterworth filter implementation"""
        if len(data) < 3:
            return data
            
        nyquist = 0.5 * self.fps
        normal_cutoff = cutoff / nyquist
        
        # Filter coefficients
        c = 1.0 / math.tan(math.pi * normal_cutoff)
        c_squared = c * c
        sqrt2 = math.sqrt(2)
        
        b0 = 1.0 / (1.0 + sqrt2 * c + c_squared)
        b1 = 2 * b0
        b2 = b0
        
        a1 = 2 * (1 - c_squared) * b0
        a2 = (1 - sqrt2 * c + c_squared) * b0
        
        # Apply filter
        y = [0] * len(data)
        for i in range(2, len(data)):
            y[i] = (b0 * data[i] + b1 * data[i-1] + b2 * data[i-2] - 
                    a1 * y[i-1] - a2 * y[i-2])
        
        return y

    def bandpass_filter(self, data, low_cutoff, high_cutoff):
        """Bandpass filter using low and high pass filters"""
        if len(data) < 3:
            return data
            
        # High-pass component
        hp_data = self.butterworth_filter(data, low_cutoff)
        hp_data = [data[i] - hp_data[i] for i in range(len(data))]
        
        # Low-pass component
        return self.butterworth_filter(hp_data, high_cutoff)
    

    def detrend_signal(self, signal):
        if len(signal) < 2:
            return signal
        x = np.arange(len(signal))
        coeffs = np.polyfit(x, signal, 1)
        trend = np.polyval(coeffs, x)
        return signal - trend


    def find_peaks(self, signal, min_distance_samples):
        """Improved peak detection algorithm"""
        if len(signal) < 3:
            return []
            
        # Calculate dynamic threshold
        signal_mean = np.mean(signal)
        signal_std = np.std(signal)
        threshold = signal_mean + 0.5 * signal_std
        
        peaks = []
        
        for i in range(1, len(signal)-1):
            # Peak must be above threshold and a local maximum
            if signal[i] > threshold and signal[i] > signal[i-1] and signal[i] > signal[i+1]:
                if not peaks or (i - peaks[-1]) >= min_distance_samples:
                    peaks.append(i)
        
        return peaks

    def calculate_signal_quality(self, peaks):
        """Estimate signal quality based on peak consistency"""
        if len(peaks) < 2:
            return 0
            
        intervals = []
        for i in range(1, len(peaks)):
            intervals.append(peaks[i] - peaks[i-1])
        
        if not intervals:
            return 0
            
        avg_interval = np.mean(intervals)
        std_interval = np.std(intervals)
        
        # Quality is higher when intervals are consistent
        return max(0, min(100, 100 * (1 - std_interval / avg_interval)))

    def add_frame(self, frame):
        current_time = time.time()
        
        # Convert to grayscale for face detection
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        
        # Detect faces
        faces = self.face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(100, 100)
        )
        
        if len(faces) > 0:
            (x, y, w, h) = faces[0]
            self.face_detected = True
            self.last_face_time = current_time
            
            # Get cheek ROIs
            left_roi, right_roi = self.get_face_roi(frame, (x, y, w, h))
            
        if left_roi is not None and right_roi is not None:
            # Gabungkan dua ROI
            merged_roi = np.concatenate((left_roi, right_roi), axis=1)
    
            # Tambahkan ke buffer ROI sequence (EVM)
            self.roi_sequence.append(merged_roi)
            if len(self.roi_sequence) > self.buffer_size:
                self.roi_sequence.pop(0)

            # Ambil rata-rata RGB
            mean_rgb = np.mean(merged_roi.reshape(-1, 3), axis=0)
            self.rgb_buffer.append(mean_rgb)
        if len(self.rgb_buffer) > self.buffer_size:
                self.rgb_buffer.pop(0)
    
            # Masih simpan channel G untuk kompatibilitas lama
        green_value = mean_rgb[1]
        self.signal_buffer.append(green_value)
        self.timestamps.append(current_time)

        if len(self.signal_buffer) > self.buffer_size:
            self.signal_buffer.pop(0)
            self.timestamps.pop(0)
    
        return (x, y, w, h), left_roi, right_roi

        
        # Cek jika wajah tidak terdeteksi > 3 detik
        if current_time - self.last_face_time > 3:
            self.face_detected = False
            self.reset()
            
        return None, None, None
    
    def process_signal(self):
        if len(self.signal_buffer) < 30 or not self.face_detected:
            self.bpm = 0
            self.respiration = 0
            self.signal_quality = 0
            return
        
        # Apply moving average
        if len(self.rgb_buffer) < 30:
            return

        chrom_signal = self.extract_chrom(self.rgb_buffer)

        if len(self.roi_sequence) >= 30:
            evm_output = self.apply_evm_to_roi(np.array(self.roi_sequence))
            if evm_output is not None:
                chrom_signal += evm_output[:, 1]
        
        smoothed = chrom_signal
        # Bandpass filter (0.7-4 Hz = 42-240 BPM)
        nyq = 0.5 * self.fps
        low = 0.7 / nyq
        high = 4.0 / nyq
        b, a = butter(2, [low, high], btype='band')
        
        try:
            # Apply bandpass filter
            filtered = filtfilt(b, a, smoothed)
            
            # Find peaks
            min_peak_distance = int(0.4 * self.fps)  # minimal 0.4 seconds between peaks
            peaks = self.find_peaks(filtered, min_peak_distance)
            
            if len(peaks) > 1:
                # Calculate BPM
                peak_times = [self.timestamps[i] for i in peaks]
                intervals = np.diff(peak_times)
                avg_interval = np.mean(intervals)
                self.bpm = 60 / avg_interval
                if not hasattr(self, 'bpm_history'):
                    self.bpm_history = []
                self.bpm_history.append(self.bpm)
                if len(self.bpm_history) > 5:
                    self.bpm_history.pop(0)
                self.bpm = np.median(self.bpm_history)

                # Calculate signal quality
                self.signal_quality = self.calculate_signal_quality(peaks)
                
                # Calculate respiration rate (from low-frequency components)
                resp_filtered = self.bandpass_filter(smoothed, self.resp_low_cutoff, self.resp_high_cutoff)
                resp_peaks = self.find_peaks(resp_filtered, int(1.0 * self.fps))
                
                if len(resp_peaks) > 1:
                    resp_intervals = np.diff([self.timestamps[i] for i in resp_peaks])
                    self.respiration = 60 / np.mean(resp_intervals)
            
        except Exception as e:
            print("Signal processing error:", e)
            self.bpm = 0
            self.respiration = 0

# Inisialisasi processor untuk webcam
webcam_processor = rPPGProcessor()

# Fungsi untuk menyimpan data dari Pi
def save_pi_data(device_id, bpm, respiration, signal_quality):
    conn = sqlite3.connect('pi_data.db')
    c = conn.cursor()
    c.execute("INSERT INTO measurements (device_id, bpm, respiration, signal_quality) VALUES (?, ?, ?, ?)",
              (device_id, bpm, respiration, signal_quality))
    conn.commit()
    conn.close()

# Endpoint untuk menerima data dari Raspberry Pi
@app.route('/api/pi', methods=['POST'])
def receive_pi_data():
    try:
        data = request.json
        device_id = data.get('device_id', 'PI-001')
        bpm = data['bpm']
        respiration = data['respiration']
        signal_quality = data['signal_quality']
        print(f"Received from {device_id}: BPM={bpm}, Resp={respiration}, Quality={signal_quality}")
        # Simpan ke database
        save_pi_data(device_id, bpm, respiration, signal_quality)
        
        return jsonify({'status': 'success'})
        
    except Exception as e:
        print("Error receiving Pi data:", e)
        return jsonify({'error': str(e)})

# Endpoint untuk mengambil data terbaru dari Pi
@app.route('/api/latest/<device_id>', methods=['GET'])
def get_latest_data(device_id):
    try:
        conn = sqlite3.connect('pi_data.db')
        c = conn.cursor()
        c.execute("SELECT * FROM measurements WHERE device_id = ? ORDER BY timestamp DESC LIMIT 1", (device_id,))
        row = c.fetchone()
        conn.close()
        
        if row:
            return jsonify({
                'status': 'online',
                'data': {
                    'bpm': row[2],
                    'respiration': row[3],
                    'signal_quality': row[4],
                    'timestamp': row[5]
                }
            })
        else:
            return jsonify({'status': 'offline'})
            
    except Exception as e:
        return jsonify({'error': str(e)})

# Endpoint untuk pengolahan webcam
@app.route('/api/webcam', methods=['POST'])
def process_webcam():
    try:
        print("Received webcam frame")
        data = request.json['frame']
        header, encoded = data.split(",", 1)
        img_bytes = base64.b64decode(encoded)
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        # Proses frame
        face, roi_left, roi_right = webcam_processor.add_frame(frame)
        
        # Proses sinyal
        webcam_processor.process_signal()
        
        # Buat visualisasi ROI
        if face is not None:
            (x, y, w, h) = face
            cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
            
            if roi_left is not None:
                # Draw left cheek ROI
                left_x = x + int(w * 0.25) - webcam_processor.roi_size // 2
                left_y = y + int(h * 0.6)
                cv2.rectangle(frame, (left_x, left_y), 
                             (left_x + webcam_processor.roi_size, left_y + webcam_processor.roi_size), 
                             (0, 0, 255), 2)
                
            if roi_right is not None:
                # Draw right cheek ROI
                right_x = x + int(w * 0.75) - webcam_processor.roi_size // 2
                right_y = y + int(h * 0.6)
                cv2.rectangle(frame, (right_x, right_y), 
                             (right_x + webcam_processor.roi_size, right_y + webcam_processor.roi_size), 
                             (0, 0, 255), 2)
        
        # Konversi frame ke base64 untuk respons
        _, buffer = cv2.imencode('.jpg', frame)
        frame_base64 = base64.b64encode(buffer).decode('utf-8')
        
        return jsonify({
            'bpm': round(webcam_processor.bpm, 1),
            'respiration': round(webcam_processor.respiration, 1),
            'signal_quality': webcam_processor.signal_quality,
            'face_detected': webcam_processor.face_detected,
            'frame': 'data:image/jpeg;base64,' + frame_base64
        })
        
    except Exception as e:
        print("Error:", e)
        return jsonify({'error': str(e)})

@app.route('/')
def index():
    return render_template('index.html')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)