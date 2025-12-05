"""
语音识别模块
使用 faster-whisper 进行语音转文字
"""

import threading
import queue
import time
import numpy as np
from faster_whisper import WhisperModel
from settings import settings
from logger import log_info, log_warning, log_error, log_performance


class SpeechRecognizer:
    """语音识别类，使用 faster-whisper 进行语音转文字"""
    
    def __init__(self, audio_queue: queue.Queue, text_queue: queue.Queue):
        """
        初始化语音识别器
        
        Args:
            audio_queue: 音频数据队列
            text_queue: 识别结果队列
        """
        self.audio_queue = audio_queue
        self.text_queue = text_queue
        self.running = False
        self.thread = None
        self.model = None
        self.model_loaded = False
        
        self.sample_rate = settings.audio_sample_rate
        self.chunk_size = self.sample_rate * settings.audio_chunk_duration
        self.step_size = self.sample_rate * settings.audio_step_duration
        
        # 去重相关
        self.last_text = ""
        self.last_text_time = 0
        
    def _load_model(self):
        """加载 Whisper 模型"""
        if self.model_loaded:
            return True
            
        model_name = settings.whisper_model
        device = settings.whisper_device
        compute_type = settings.whisper_compute_type
        log_info(f"正在加载 Whisper 模型 ({model_name})...")
        try:
            self.model = WhisperModel(
                model_name,
                device=device,
                compute_type=compute_type
            )
            self.model_loaded = True
            log_info(f"Whisper 模型加载完成 (设备: {device}, 精度: {compute_type})")
            return True
        except Exception as e:
            log_error(f"模型加载失败: {e}")
            return False
    
    def preload_model(self, callback=None):
        """预加载模型（在后台线程中）"""
        def load():
            success = self._load_model()
            if callback:
                callback(success)
        
        thread = threading.Thread(target=load, daemon=True)
        thread.start()
        return thread
    
    def is_model_loaded(self):
        """检查模型是否已加载"""
        return self.model_loaded
    
    def _recognize_loop(self):
        """语音识别循环"""
        if not self.model_loaded and not self._load_model():
            return
        
        buffer = np.zeros((0,), dtype=np.float32)
        
        while self.running:
            try:
                # 从队列获取音频数据
                t0 = time.time()
                chunk = self.audio_queue.get(timeout=0.5)
                t1 = time.time()
                
                buffer = np.concatenate((buffer, chunk))
                log_performance(f"[音频] 队列等待: {(t1-t0)*1000:.1f}ms, 缓冲区: {len(buffer)}/{self.chunk_size} 样本")
                
                # 当缓冲区有足够数据时进行识别
                if len(buffer) >= self.chunk_size:
                    segment = buffer[:self.chunk_size]
                    buffer = buffer[self.step_size:]
                    
                    # 进行语音识别
                    # Whisper 会自动检测语言
                    # task='transcribe' 保留原文，便于显示双语对照
                    t2 = time.time()
                    segments, info = self.model.transcribe(
                        segment,
                        beam_size=1,
                        vad_filter=True,
                        vad_parameters=dict(min_silence_duration_ms=500),
                        task='transcribe'  # 转录原文，保留原始语言
                    )
                    
                    # 合并识别结果
                    segments_list = list(segments)
                    t3 = time.time()
                    
                    text = " ".join(s.text for s in segments_list).strip()
                    
                    log_performance(f"[识别] Whisper耗时: {(t3-t2)*1000:.1f}ms")
                    
                    if text:
                        # 去重检查：如果新文本是上一次文本的子串或高度相似，跳过
                        if self._is_duplicate(text):
                            continue
                        
                        # 更新去重状态
                        self.last_text = text
                        self.last_text_time = time.time()
                        
                        # 获取检测到的语言
                        detected_lang = info.language if hasattr(info, 'language') else 'unknown'
                        
                        # 如果是中文，不需要翻译
                        is_chinese = detected_lang in ['zh', 'chinese', 'yue', 'cantonese']
                        
                        self.text_queue.put({
                            'text': text,
                            'language': detected_lang,
                            'is_chinese': is_chinese
                        })
                        log_info(f"[{detected_lang}] {text}")
                        
            except queue.Empty:
                continue
            except Exception as e:
                if self.running:
                    log_warning(f"识别错误: {e}")
    
    def start(self):
        """启动语音识别"""
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._recognize_loop, daemon=True)
            self.thread.start()
            log_info("语音识别已启动")
    
    def stop(self):
        """停止语音识别"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=2.0)
        # 重置去重状态
        self.last_text = ""
        self.last_text_time = 0
        log_info("语音识别已停止")
    
    def _is_duplicate(self, text: str) -> bool:
        """
        检查文本是否与上一次重复
        
        判断逻辑：
        1. 如果距离上次识别超过3秒，不算重复
        2. 如果新文本是旧文本的子串，算重复（片段重复）
        3. 如果新文本比旧文本长且包含旧文本，不算重复（更完整，应该显示）
        4. 如果新文本更短且相似度高，算重复
        """
        if not self.last_text:
            return False
        
        # 超过3秒，不算重复
        if time.time() - self.last_text_time > 3.0:
            return False
        
        # 标准化文本（去除标点和多余空格）
        def normalize(s):
            import re
            return re.sub(r'[^\w\s]', '', s.lower()).strip()
        
        new_norm = normalize(text)
        old_norm = normalize(self.last_text)
        
        # 完全相同
        if new_norm == old_norm:
            return True
        
        # 新文本是旧文本的子串（重复的片段）→ 跳过
        if new_norm in old_norm:
            return True
        
        # 旧文本是新文本的子串（新内容更完整）→ 不跳过，显示新的
        if old_norm in new_norm:
            return False
        
        # 检查相似度（简单的词重叠率）
        new_words = set(new_norm.split())
        old_words = set(old_norm.split())
        
        if not new_words or not old_words:
            return False
        
        overlap = len(new_words & old_words)
        similarity = overlap / max(len(new_words), len(old_words))
        
        # 如果新文本更长且有一定相似度，不算重复（更完整的句子）
        if len(new_norm) > len(old_norm) and similarity > 0.5:
            return False
        
        # 如果新文本更短或等长，且相似度超过70%，算重复
        if similarity > 0.7:
            return True
        
        return False
    
    def is_running(self):
        """检查是否正在运行"""
        return self.running
