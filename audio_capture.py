"""
音频捕获模块
使用 soundcard 库捕获系统音频（Loopback）
"""

import soundcard as sc
import numpy as np
import threading
import queue
from settings import settings
from logger import log_info, log_error, log_warning


class AudioCapture:
    """音频捕获类，负责捕获系统音频"""
    
    def __init__(self, audio_queue: queue.Queue):
        """
        初始化音频捕获
        
        Args:
            audio_queue: 用于存放音频数据的队列
        """
        self.audio_queue = audio_queue
        self.running = False
        self.thread = None
        self.sample_rate = settings.audio_sample_rate
        self.step_size = self.sample_rate * settings.audio_step_duration
        self.mic = None
        
    def find_loopback_device(self):
        """查找系统的 Loopback 设备"""
        # 首先尝试查找 loopback 设备
        mics = [m for m in sc.all_microphones(include_loopback=True) if m.isloopback]
        if mics:
            return mics[0]
        
        # 如果没有 loopback，尝试使用默认麦克风
        try:
            return sc.default_microphone()
        except:
            return None
    
    def _capture_loop(self):
        """音频捕获循环"""
        self.mic = self.find_loopback_device()
        if self.mic is None:
            log_error("未找到可用的音频输入设备")
            return
        
        log_info(f"正在捕获音频: {self.mic.name}")
        
        try:
            with self.mic.recorder(samplerate=self.sample_rate, blocksize=self.step_size) as recorder:
                while self.running:
                    try:
                        frames = recorder.record(numframes=self.step_size)
                        # 转换为单声道
                        if frames.ndim > 1:
                            mono = np.mean(frames, axis=1)
                        else:
                            mono = frames
                        self.audio_queue.put(mono.astype(np.float32))
                    except Exception as e:
                        if self.running:
                            log_warning(f"音频捕获错误: {e}")
        except Exception as e:
            log_error(f"无法启动音频捕获: {e}")
    
    def start(self):
        """启动音频捕获"""
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._capture_loop, daemon=True)
            self.thread.start()
            log_info("音频捕获已启动")
    
    def stop(self):
        """停止音频捕获"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)
        log_info("音频捕获已停止")
    
    def is_running(self):
        """检查是否正在运行"""
        return self.running
