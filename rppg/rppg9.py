# -*- coding: utf-8 -*-
import cv2
import numpy as np
import time
import math
import os
from picamera2 import Picamera2
from collections import deque
import RPi.GPIO as GPIO  # Import modul GPIO untuk sensor PIR
import requests 
DEVICE_ID = "PI-001"
SERVER_URL = "http://172.16.147.254:5000/api/pi"

class CleanHRMonitor:
    def __init__(self):
        # Initialize GPIO for PIR sensor
        GPIO.setmode(GPIO.BCM)
        self.PIR_PIN = 17  # GPIO pin for PIR sensor (adjust as needed)
        GPIO.setup(self.PIR_PIN, GPIO.IN)
        
        # Initialize camera
        self.camera = Picamera2()
        self.camera_config = self.camera.create_video_configuration(
            main={"size": (1280, 680), "format": "RGB888"},
            controls={"FrameRate": 30}
        )
        self.camera.configure(self.camera_config)
        
        # Load face detector
        self.face_cascade = self.load_face_cascade()
        
        # Signal processing parameters
        self.sampling_rate = 30  # Hz
        self.buffer_size = 300  # 10 seconds at 30fps
        self.signal_buffer = deque(maxlen=self.buffer_size)
        self.time_buffer = deque(maxlen=self.buffer_size)
        self.bpm = 0
        self.bpm_history = deque(maxlen=5)
        self.respiration_rate = 0
        self.respiration_history = deque(maxlen=5)
        self.signal_quality = 0
        
        # Filter parameters
        self.low_cutoff = 0.67  # Hz (40 bpm)
        self.high_cutoff = 3.0  # Hz (180 bpm)
        self.resp_low_cutoff = 0.1  # Hz (6 bpm)
        self.resp_high_cutoff = 0.5  # Hz (30 bpm)
        
        # UI parameters
        self.roi_size = 30
        self.plot_width = 300
        self.plot_height = 100
        self.plot_x = 20
        self.plot_y = 20
        self.font = cv2.FONT_HERSHEY_SIMPLEX
        self.last_update = time.time()
        self.frame_count = 0
        self.fps = 0
        
        # UI colors
        self.colors = {
            'heart_rate': (50, 50, 255),
            'respiration': (50, 255, 50),
            'signal': (255, 150, 50),
            'text': (255, 255, 255),
            'face_box': (0, 255, 0),
            'roi_box': (255, 0, 0),
            'background': (0, 0, 0, 0.7)
        }
        
        # Timer variables for PIR monitoring
        self.motion_start_time = 0
        self.motion_detected = False
        self.monitoring_active = False

    def load_face_cascade(self):
        """Load face detection classifier"""
        cascade_paths = [
            '/usr/share/opencv/haarcascades/haarcascade_frontalface_default.xml',
            '/usr/local/share/opencv4/haarcascades/haarcascade_frontalface_default.xml',
            os.path.join(os.path.dirname(__file__), 'haarcascade_frontalface_default.xml')
        ]
        
        for path in cascade_paths:
            if os.path.exists(path):
                return cv2.CascadeClassifier(path)
        
        raise FileNotFoundError("Could not find Haar Cascade file")

    def detrend_signal(self, signal):
        """Remove linear trend from signal"""
        if len(signal) < 2:
            return signal
        x = np.arange(len(signal))
        coeffs = np.polyfit(x, signal, 1)
        trend = np.polyval(coeffs, x)
        return signal - trend

    def butterworth_filter(self, data, cutoff, filter_type='low'):
        """Butterworth filter implementation"""
        if len(data) < 3:
            return data
            
        nyquist = 0.5 * self.sampling_rate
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
            
        # Detrend first
        detrended = self.detrend_signal(data)
        
        # High-pass component
        hp_data = self.butterworth_filter(detrended, low_cutoff)
        hp_data = [detrended[i] - hp_data[i] for i in range(len(detrended))]
        
        # Low-pass component
        return self.butterworth_filter(hp_data, high_cutoff)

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

    def calculate_vital_signs(self):
        """Calculate heart rate and respiration rate from signal buffer"""
        if len(self.signal_buffer) < 150:  # Need at least 5 seconds of data
            return 0, 0, 0
            
        # Calculate heart rate
        hr_filtered = self.bandpass_filter(list(self.signal_buffer), self.low_cutoff, self.high_cutoff)
        hr_peaks = self.find_peaks(hr_filtered, int(0.4 * self.sampling_rate))
        

        hr = 0
        if len(hr_peaks) >= 2:
            intervals = [self.time_buffer[hr_peaks[i]] - self.time_buffer[hr_peaks[i-1]] for i in range(1, len(hr_peaks))]
            valid_intervals = [x for x in intervals if 0.33 <= x <= 1.5]
            if valid_intervals:
                hr = min(180, max(40, 60 / np.mean(valid_intervals)))
        
        # Calculate respiration rate (from low-frequency components)
        resp_filtered = self.bandpass_filter(list(self.signal_buffer), self.resp_low_cutoff, self.resp_high_cutoff)
        resp_peaks = self.find_peaks(resp_filtered, int(1.0 * self.sampling_rate))
        
        resp = 0
        if len(resp_peaks) >= 2:
            intervals = [self.time_buffer[resp_peaks[i]] - self.time_buffer[resp_peaks[i-1]] for i in range(1, len(resp_peaks))]
            valid_intervals = [x for x in intervals if 2.0 <= x <= 10.0]
            if valid_intervals:
                resp = min(30, max(6, 60 / np.mean(valid_intervals)))
        
        # Calculate signal quality
        quality = self.calculate_signal_quality(hr_peaks)
        
        return hr, resp, quality

    def send_data_to_server(self):
        try:
            payload = {
                "device_id": "PI-001",  # Sesuaikan ID perangkat
                "bpm": int(self.bpm),
                "respiration": int(self.respiration_rate),
                "signal_quality": int(self.signal_quality)
            }
            response = requests.post("http://127.0.0.1:5000/api/pi", json=payload)  # Ganti IP sesuai Flask server Anda
            print("✅ Data sent to server:", payload, "| Status:", response.status_code)
        except Exception as e:
            print("❌ Failed to send data:", e)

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

    def draw_transparent_rect(self, frame, top_left, bottom_right, color, alpha):
        """Draw semi-transparent rectangle"""
        x1, y1 = top_left
        x2, y2 = bottom_right
        
        # Pastikan koordinat dalam batas frame
        x1 = max(0, x1)
        y1 = max(0, y1)
        x2 = min(frame.shape[1], x2)
        y2 = min(frame.shape[0], y2)
        
        if x2 <= x1 or y2 <= y1:
            return frame
            
        # Ekstrak region of interest
        roi = frame[y1:y2, x1:x2]
        
        # Buat rectangle warna solid
        rect = np.zeros_like(roi)
        rect[:] = color
        
        # Blend rectangle dengan ROI
        blended = cv2.addWeighted(roi, 1.0 - alpha, rect, alpha, 0)
        
        # Masukkan kembali ke frame
        frame[y1:y2, x1:x2] = blended
        return frame
    
    def draw_value_with_unit(self, frame, value, unit, position, font, value_scale, unit_scale, color_value, color_unit, thickness_value, thickness_unit):
        """Draw value and unit as a single text element with proper alignment"""
        value_str = str(value)
        
        # Calculate text sizes
        (value_width, value_height), _ = cv2.getTextSize(value_str, font, value_scale, thickness_value)
        (unit_width, unit_height), _ = cv2.getTextSize(unit, font, unit_scale, thickness_unit)
        
        # Draw value
        cv2.putText(frame, value_str, position, font, value_scale, color_value, thickness_value)
        
        # Calculate unit position (aligned with baseline)
        unit_x = position[0] + value_width
        # Adjust vertical position for better alignment
        unit_y = position[1] + int(value_height * 0.2)
        
        # Draw unit
        cv2.putText(frame, unit, (unit_x, unit_y), font, unit_scale, color_unit, thickness_unit)
        
        # Return combined width for layout purposes
        return value_width + unit_width

    def draw_minimal_ui(self, frame):
        """Draw vital signs with transparent containers"""
        display_bpm = int(np.median(self.bpm_history)) if self.bpm_history else 0
        display_br = int(np.median(self.respiration_history)) if self.respiration_history else 0

        h, w, _ = frame.shape
        
        # === Panel Container Parameters ===
        panel_width = 300
        panel_height = 300
        corner_radius = 15
        alpha = 0.7  # Transparansi
        
        # === Heart Rate Panel (Kiri) ===
        hr_top_left = (10, h - panel_height - 10)
        hr_bottom_right = (10 + panel_width, h - 10)
        
        # Gambar background transparan
        frame = self.draw_transparent_rect(
            frame, 
            hr_top_left, 
            hr_bottom_right, 
            (30, 30, 30),  # Warna gelap
            alpha
        )
        
        # Isi konten panel
        cv2.putText(frame, "Average", (hr_top_left[0] + 20, hr_top_left[1] + 50), 
                   self.font, 1.5, (0, 199, 249), 3)
        cv2.putText(frame, "Heart Rate", (hr_top_left[0] + 19, hr_top_left[1] + 90), 
                   self.font, 1.1, (200, 200, 200), 2)
        
        # Draw heart rate value with unit
        self.draw_value_with_unit(
            frame,
            value=display_bpm,
            unit="/min",
            position=(hr_top_left[0] + 19, hr_top_left[1] + 160),
            font=self.font,
            value_scale=2.4,
            unit_scale=1.5,
            color_value=(0, 199, 249),
            color_unit=(0, 199, 249),
            thickness_value=4,
            thickness_unit=3
        )
        
        # Heart rate bar
        cv2.putText(frame, "Measurement", (hr_top_left[0] + 20, hr_top_left[1] + 210), 
                   self.font, 0.6, (200, 200, 200), 1)
        bar_start = (hr_top_left[0] + 22, hr_top_left[1] + 220)
        bar_end = (hr_top_left[0] + panel_width - 15, hr_top_left[1] + 240)
        cv2.rectangle(frame, bar_start, bar_end, (50, 50, 50), -1)
        if 40 <= display_bpm <= 180:
            bar_fill = int((display_bpm - 40) / 140.0 * (bar_end[0] - bar_start[0]))
            cv2.rectangle(
                frame, 
                bar_start, 
                (bar_start[0] + bar_fill, bar_end[1]), 
                (0, 199, 249), 
                -1
            )
        
        # === Breathing Rate Panel (Kanan) ===
        br_top_left = (w - panel_width - 10, h - panel_height - 10)
        br_bottom_right = (w - 10, h - 10)
        
        # Gambar background transparan
        frame = self.draw_transparent_rect(
            frame, 
            br_top_left, 
            br_bottom_right, 
            (30, 30, 30),  # Warna gelap
            alpha
        )
        
        # Isi konten panel
        cv2.putText(frame, "Average", (br_top_left[0] + 20, br_top_left[1] + 50), 
                   self.font, 1.5, (50, 255, 50), 3)
        cv2.putText(frame, "Breathing Rate", (br_top_left[0] + 19, br_top_left[1] + 90), 
                   self.font, 1.1, (200, 200, 200), 2)
                   
        # Draw breathing rate value with unit
        self.draw_value_with_unit(
            frame,
            value=display_br,
            unit="/min",
            position=(br_top_left[0] + 19, br_top_left[1] + 160),
            font=self.font,
            value_scale=2.4,
            unit_scale=1.5,
            color_value=(50, 255, 50),
            color_unit=(50, 255, 50),
            thickness_value=4,
            thickness_unit=3
        )
        
        # Breathing rate bar
        cv2.putText(frame, "Measurement", (br_top_left[0] + 20, br_top_left[1] + 210), 
                   self.font, 0.6, (200, 200, 200), 1)
        bar_start = (br_top_left[0] + 15, br_top_left[1] + 220)
        bar_end = (br_top_left[0] + panel_width - 15, br_top_left[1] + 240)
        cv2.rectangle(frame, bar_start, bar_end, (50, 50, 50), -1)
        if 6 <= display_br <= 30:
            bar_fill = int((display_br - 6) / 24.0 * (bar_end[0] - bar_start[0]))
            cv2.rectangle(
                frame, 
                bar_start, 
                (bar_start[0] + bar_fill, bar_end[1]), 
                (50, 255, 50), 
                -1
            )
        
        # Tambahkan mini grafik sinyal (PPG)
        def draw_mini_plot(signal, origin):
            if len(signal) < 10:
                return
            w_plot, h_plot = panel_width - 30, 30
            # Normalisasi sinyal
            min_val = min(signal)
            max_val = max(signal)
            if max_val == min_val:
                return
            norm = [(x - min_val) / (max_val - min_val) for x in signal]
            for i in range(1, len(norm)):
                x1 = origin[0] + int((i - 1) / len(norm) * w_plot)
                y1 = origin[1] + int(h_plot - norm[i - 1] * h_plot)
                x2 = origin[0] + int(i / len(norm) * w_plot)
                y2 = origin[1] + int(h_plot - norm[i] * h_plot)
                cv2.line(frame, (x1, y1), (x2, y2), (255, 200, 200), 2)

        # Gambar mini plot di bagian bawah panel
        draw_mini_plot(list(self.signal_buffer)[-100:], (hr_top_left[0] + 20, hr_top_left[1] + 250))
        draw_mini_plot(list(self.signal_buffer)[-100:], (br_top_left[0] + 20, br_top_left[1] + 250))

        return frame

    def process_frame(self, frame):
        """Process each camera frame"""
        # Convert to grayscale for face detection
        gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
        gray = cv2.equalizeHist(gray)
        
        # Detect faces
        faces = self.face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(100, 100)
        )
        
        signal_value = None
        
        for face in faces:
            # Draw minimal face bounding box
            x, y, w, h = face
            cv2.rectangle(frame, (x, y), (x+w, y+h), self.colors['face_box'], 1)
            
            # Get cheek ROIs
            left_roi, right_roi = self.get_face_roi(frame, face)
            
            if left_roi is not None and right_roi is not None:
                # Draw minimal ROI boxes
                left_x = x + int(w * 0.25) - self.roi_size // 2
                left_y = y + int(h * 0.6)
                right_x = x + int(w * 0.75) - self.roi_size // 2
                right_y = y + int(h * 0.6)
                
                cv2.rectangle(frame, (left_x, left_y), 
                             (left_x+self.roi_size, left_y+self.roi_size), 
                             self.colors['roi_box'], 1)
                cv2.rectangle(frame, (right_x, right_y), 
                             (right_x+self.roi_size, right_y+self.roi_size), 
                             self.colors['roi_box'], 1)
                
                # Extract green channel values
                left_g = np.mean(left_roi[:, :, 1])
                right_g = np.mean(right_roi[:, :, 1])
                signal_value = (left_g + right_g) / 2
        
        return frame, signal_value

    def run(self):
        """Main processing loop"""
        self.camera.start()
        print("Minimal HR monitor started. Press 'q' to quit.")
        
        try:
            while True:
                start_time = time.time()
                current_time = time.time()
                
                # Check PIR sensor
                pir_state = GPIO.input(self.PIR_PIN)
                
                # Start monitoring when motion is detected
                if pir_state == GPIO.HIGH and not self.monitoring_active:
                    print("Motion detected! Starting monitoring for 25 seconds.")
                    self.motion_detected = True
                    self.monitoring_active = True
                    self.motion_start_time = current_time
                    # Reset buffers when starting new session
                    self.signal_buffer.clear()
                    self.time_buffer.clear()
                    self.bpm_history.clear()
                    self.respiration_history.clear()
                
                # Stop monitoring after 25 seconds
                if (self.monitoring_active and 
                    current_time - self.motion_start_time >= 25.0):
                    print("Monitoring completed (25 seconds elapsed).")
                    self.monitoring_active = False
                    self.motion_detected = False
                
                # Process frames only when monitoring is active
                if self.monitoring_active:
                    # Capture frame
                    frame = self.camera.capture_array()
                    
                    # Process frame
                    processed_frame, signal_value = self.process_frame(frame)
                    
                    # Update signal buffer
                    if signal_value is not None:
                        self.signal_buffer.append(signal_value)
                        self.time_buffer.append(current_time)
                    
                    # Update vital signs every second
                    if current_time - self.last_update > 1.0:
                        self.bpm, self.respiration_rate, self.signal_quality = self.calculate_vital_signs()
                        if self.bpm > 0:
                            self.bpm_history.append(self.bpm)
                        if self.respiration_rate > 0:
                            self.respiration_history.append(self.respiration_rate)
                        self.send_data_to_server()
                        self.last_update = current_time
                    
                    # Draw UI with timer information
                    processed_frame = self.draw_minimal_ui(processed_frame)
                    
                    # Display timer
                    elapsed = int(current_time - self.motion_start_time)
                    remaining = max(0, 25 - elapsed)
                    timer_text = f"Monitoring: {remaining}s remaining"
                    cv2.putText(processed_frame, timer_text, (20, 50), 
                               self.font, 0.8, (0, 255, 255), 2)
                    
                    # Calculate FPS
                    self.frame_count += 1
                    elapsed_time = current_time - start_time
                    if elapsed_time > 0:
                        self.fps = 1.0 / elapsed_time
                    
                    # Show frame
                    cv2.imshow('Minimal HR Monitor', processed_frame)
                else:
                    # Create blank frame when not monitoring
                    blank_frame = np.zeros((680, 1280, 3), dtype=np.uint8)
                    
                    if pir_state == GPIO.LOW:
                        status_text = "No motion detected"
                        instruction = "Waiting for movement..."
                    else:
                        status_text = "Monitoring completed"
                        instruction = "Waiting for new movement..."
                    
                    cv2.putText(blank_frame, status_text, (400, 300), 
                               cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                    cv2.putText(blank_frame, instruction, (350, 350), 
                               cv2.FONT_HERSHEY_SIMPLEX, 1, (200, 200, 200), 2)
                    
                    # Display blank frame
                    cv2.imshow('Minimal HR Monitor', blank_frame)
                
                # Exit on 'q' key
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
                    
        finally:
            self.camera.stop()
            GPIO.cleanup()
            cv2.destroyAllWindows()
            print("Monitoring stopped.")

if __name__ == '__main__':
    # Download Haar Cascade file if not found
    cascade_file = 'haarcascade_frontalface_default.xml'
    if not os.path.exists(cascade_file):
        print("Downloading Haar Cascade file...")
        os.system('wget https://raw.githubusercontent.com/opencv/opencv/master/data/haarcascades/haarcascade_frontalface_default.xml')
    
    monitor = CleanHRMonitor()
    monitor.run()
