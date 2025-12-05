"""
用户设置管理模块
从 settings.json 文件加载和保存用户配置
"""

import json
import os

# 设置文件路径
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")

# 默认设置
DEFAULT_SETTINGS = {
    # Whisper 语音识别设置 (使用 faster-whisper，基于 CTranslate2)
    "whisper": {
        "model": "large-v3",  # 可选: tiny, base, small, medium, large-v2, large-v3
        "device": "cuda",     # 可选: cuda, cpu
        "compute_type": "float16"  # 可选: float16, int8, float32
    },
    
    # 翻译模型设置 (使用 CTranslate2 加速)
    # 推荐使用 NLLB-200-3.3B，质量最好
    "translation": {
        "model": "facebook/nllb-200-3.3B",  # NLLB-200 3.3B 参数版本
        "device": "cuda",   # 可选: cuda, cpu
        "max_length": 200   # 翻译输出最大长度（防止异常重复）
    },
    
    # 音频捕获设置
    "audio": {
        "sample_rate": 16000,
        "chunk_duration": 3,  # 每次处理的音频时长（秒）
        "step_duration": 1    # 滑动窗口步长（秒）
    },
    
    # 字幕窗口设置
    "subtitle": {
        "font": "Microsoft YaHei",
        "font_size": 16,
        "fg_color": "white",
        "bg_color": "black",
        "opacity": 0.8,
        "min_width": 600,
        "min_height": 80,
        "clear_delay": 5.0
    }
}


class Settings:
    """设置管理类"""
    
    _instance = None
    _settings = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance
    
    def _load(self):
        """加载设置"""
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                    self._settings = json.load(f)
                # 合并缺失的默认值
                self._merge_defaults(self._settings, DEFAULT_SETTINGS)
            except Exception as e:
                print(f"加载设置失败: {e}，使用默认设置")
                self._settings = DEFAULT_SETTINGS.copy()
        else:
            self._settings = DEFAULT_SETTINGS.copy()
            self._save()  # 创建默认设置文件
    
    def _merge_defaults(self, settings, defaults):
        """递归合并缺失的默认值"""
        for key, value in defaults.items():
            if key not in settings:
                settings[key] = value
            elif isinstance(value, dict) and isinstance(settings.get(key), dict):
                self._merge_defaults(settings[key], value)
    
    def _save(self):
        """保存设置到文件"""
        try:
            with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self._settings, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存设置失败: {e}")
    
    def get(self, *keys, default=None):
        """获取设置值
        
        Args:
            *keys: 设置键路径，如 get('whisper', 'model')
            default: 默认值
            
        Returns:
            设置值
        """
        value = self._settings
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        return value
    
    def set(self, *keys, value):
        """设置值
        
        Args:
            *keys: 设置键路径，最后一个是值
            value: 要设置的值
        """
        if len(keys) < 1:
            return
            
        target = self._settings
        for key in keys[:-1]:
            if key not in target:
                target[key] = {}
            target = target[key]
        
        target[keys[-1]] = value
        self._save()
    
    def get_all(self):
        """获取所有设置"""
        return self._settings.copy()
    
    # 便捷访问方法
    @property
    def whisper_model(self):
        return self.get('whisper', 'model', default='medium')
    
    @property
    def whisper_device(self):
        return self.get('whisper', 'device', default='cuda')
    
    @property
    def whisper_compute_type(self):
        return self.get('whisper', 'compute_type', default='float16')
    
    @property
    def translation_model(self):
        return self.get('translation', 'model', default='Helsinki-NLP/opus-mt-en-zh')
    
    @property
    def translation_device(self):
        return self.get('translation', 'device', default='cuda')
    
    @property
    def translation_max_length(self):
        return self.get('translation', 'max_length', default=200)
    
    @property
    def audio_sample_rate(self):
        return self.get('audio', 'sample_rate', default=16000)
    
    @property
    def audio_chunk_duration(self):
        return self.get('audio', 'chunk_duration', default=3)
    
    @property
    def audio_step_duration(self):
        return self.get('audio', 'step_duration', default=1)
    
    @property
    def subtitle_font(self):
        return self.get('subtitle', 'font', default='Microsoft YaHei')
    
    @property
    def subtitle_font_size(self):
        return self.get('subtitle', 'font_size', default=16)
    
    @property
    def subtitle_fg_color(self):
        return self.get('subtitle', 'fg_color', default='white')
    
    @property
    def subtitle_bg_color(self):
        return self.get('subtitle', 'bg_color', default='black')
    
    @property
    def subtitle_opacity(self):
        return self.get('subtitle', 'opacity', default=0.8)
    
    @property
    def subtitle_min_width(self):
        return self.get('subtitle', 'min_width', default=600)
    
    @property
    def subtitle_min_height(self):
        return self.get('subtitle', 'min_height', default=80)
    
    @property
    def subtitle_clear_delay(self):
        return self.get('subtitle', 'clear_delay', default=5.0)


# 全局单例
settings = Settings()
