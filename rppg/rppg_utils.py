import numpy as np
from scipy.signal import butter, filtfilt, find_peaks
import time

def bandpass_filter(signal, fs=30, low=0.75, high=4):
    nyq = 0.5 * fs
    b, a = butter(3, [low/nyq, high/nyq], btype='band')
    return filtfilt(b, a, signal)

class RPPGProcessor:
    def __init__(self, fps=30, max_len=300):
        self.fps = fps
        self.max_len = max_len
        self.signal = []
        self.timestamps = []

    def add_sample(self, green_value):
        self.signal.append(green_value)
        self.timestamps.append(time.time())
        if len(self.signal) > self.max_len:
            self.signal = self.signal[-self.max_len:]
            self.timestamps = self.timestamps[-self.max_len:]

    def estimate_bpm(self):
        if len(self.signal) < self.fps * 5:
            return None
        filtered = bandpass_filter(np.array(self.signal), self.fps)
        peaks, _ = find_peaks(filtered, distance=self.fps/2)
        if len(peaks) < 2:
            return None
        peak_times = [self.timestamps[i] for i in peaks]
        intervals = np.diff(peak_times)
        avg_interval = np.mean(intervals)
        return 60 / avg_interval
