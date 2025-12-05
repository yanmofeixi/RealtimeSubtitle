"""
翻译模块
使用 CTranslate2 加速的 NLLB-200 模型进行高速翻译
"""

import threading
import queue
import time
import os
import sys
from settings import settings
from logger import log_info, log_warning, log_error, log_performance


class Translator:
    """翻译类，使用 CTranslate2 加速的 NLLB-200 模型"""
    
    def __init__(self, text_queue: queue.Queue, result_queue: queue.Queue):
        """
        初始化翻译器
        
        Args:
            text_queue: 待翻译文本队列
            result_queue: 翻译结果队列
        """
        self.text_queue = text_queue
        self.result_queue = result_queue
        self.running = False
        self.thread = None
        self.translator = None
        self.tokenizer = None
        self.model_name = settings.translation_model
        self.max_length = settings.translation_max_length
        self.device = settings.translation_device
        self.model_loaded = False
        self.skip_translation = False  # 仅原文模式时跳过翻译
        
        # CTranslate2 模型缓存路径
        self.ct2_model_path = self._get_ct2_model_path()
        # Tokenizer 本地缓存路径
        self.tokenizer_path = self._get_tokenizer_path()
    
    def _get_base_path(self) -> str:
        """获取程序基础路径（支持打包后的路径）"""
        if getattr(sys, 'frozen', False):
            # 打包后的路径
            return os.path.dirname(sys.executable)
        else:
            # 开发时的路径
            return os.path.dirname(__file__)
        
    def _get_ct2_model_path(self) -> str:
        """获取 CTranslate2 模型路径"""
        # 从模型名提取简短名称
        model_short = self.model_name.replace("/", "_").replace("-", "_")
        cache_dir = os.path.join(self._get_base_path(), "models", model_short + "_ct2")
        return cache_dir
    
    def _get_tokenizer_path(self) -> str:
        """获取 Tokenizer 本地缓存路径"""
        model_short = self.model_name.replace("/", "_").replace("-", "_")
        cache_dir = os.path.join(os.path.dirname(__file__), "models", model_short + "_tokenizer")
        return cache_dir
    
    def _ensure_tokenizer_cached(self):
        """确保 tokenizer 已缓存到本地"""
        if os.path.exists(self.tokenizer_path):
            return True
        
        log_info("首次运行，缓存 tokenizer 到本地...")
        try:
            from transformers import AutoTokenizer
            
            # 从 HuggingFace 下载并保存到本地
            tokenizer = AutoTokenizer.from_pretrained(
                self.model_name, 
                src_lang="eng_Latn"
            )
            tokenizer.save_pretrained(self.tokenizer_path)
            log_info(f"Tokenizer 已缓存到: {self.tokenizer_path}")
            return True
        except Exception as e:
            log_error(f"Tokenizer 缓存失败: {e}")
            return False
    
    def _convert_model(self):
        """将 HuggingFace 模型转换为 CTranslate2 格式"""
        if os.path.exists(self.ct2_model_path):
            log_info(f"使用已转换的 CTranslate2 模型: {self.ct2_model_path}")
            return True
        
        log_info(f"正在转换模型到 CTranslate2 格式...")
        log_info(f"这可能需要几分钟，只需执行一次...")
        
        try:
            import subprocess
            import sys
            
            # 创建模型目录
            os.makedirs(os.path.dirname(self.ct2_model_path), exist_ok=True)
            
            # 使用 ct2-transformers-converter 转换模型
            result = subprocess.run([
                sys.executable, "-m", "ctranslate2.converters.transformers",
                "--model", self.model_name,
                "--output_dir", self.ct2_model_path,
                "--quantization", "float16",  # 使用 float16 加速
                "--force"
            ], capture_output=True, text=True)
            
            if result.returncode != 0:
                log_error(f"模型转换失败: {result.stderr}")
                return False
            
            log_info(f"模型转换完成: {self.ct2_model_path}")
            return True
        except Exception as e:
            log_error(f"模型转换失败: {e}")
            return False
        
    def _load_model(self):
        """加载 CTranslate2 翻译模型"""
        if self.model_loaded:
            return True
            
        log_info(f"正在加载翻译模型 ({self.model_name})...")
        log_info("注意: 首次加载需要约 20 秒，请耐心等待...")
        
        try:
            import ctranslate2
            from transformers import AutoTokenizer
            import time
            
            # 首先检查/转换模型
            if not self._convert_model():
                return False
            
            # 确保 tokenizer 已缓存
            self._ensure_tokenizer_cached()
            
            # 加载 tokenizer（优先从本地缓存加载）
            log_info("加载 tokenizer...")
            tokenizer_source = self.tokenizer_path if os.path.exists(self.tokenizer_path) else self.model_name
            self.tokenizer = AutoTokenizer.from_pretrained(
                tokenizer_source, 
                src_lang="eng_Latn"
            )
            
            # 加载 CTranslate2 模型
            log_info("加载 CTranslate2 模型到 GPU...")
            t0 = time.time()
            self.translator = ctranslate2.Translator(
                self.ct2_model_path,
                device=self.device,
                compute_type="float16" if self.device == "cuda" else "default"
            )
            load_time = time.time() - t0
            
            # 预热模型
            log_info("预热模型...")
            warmup_tokens = self.tokenizer.convert_ids_to_tokens(
                self.tokenizer.encode("Hello")
            )
            self.translator.translate_batch(
                [warmup_tokens], 
                target_prefix=[["zho_Hans"]], 
                beam_size=2
            )
            
            self.model_loaded = True
            log_info(f"翻译模型加载完成! (耗时: {load_time:.1f}s, 设备: {self.device})")
            return True
        except Exception as e:
            log_error(f"翻译模型加载失败: {e}")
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
    
    def _detect_repetition(self, text: str) -> bool:
        """检测翻译结果是否包含异常重复"""
        if len(text) < 10:
            return False
        # 检测连续重复的字符
        for i in range(len(text) - 5):
            char = text[i]
            if text[i:i+6] == char * 6:
                return True
        # 检测连续重复的词组
        words = text.split()
        if len(words) >= 4:
            for i in range(len(words) - 3):
                if words[i] == words[i+1] == words[i+2] == words[i+3]:
                    return True
        return False
    
    def _translate(self, text: str) -> str:
        """使用 CTranslate2 翻译文本"""
        if not self.translator or not self.tokenizer:
            return text
        
        try:
            # Tokenize 输入
            source_tokens = self.tokenizer.convert_ids_to_tokens(
                self.tokenizer.encode(text)
            )
            
            # 目标语言前缀 (简体中文)
            target_prefix = ["zho_Hans"]
            
            # 执行翻译
            results = self.translator.translate_batch(
                [source_tokens],
                target_prefix=[target_prefix],
                max_decoding_length=self.max_length,
                beam_size=2,
                repetition_penalty=1.5,
                no_repeat_ngram_size=3
            )
            
            # 解码输出 (跳过目标语言标记)
            target_tokens = results[0].hypotheses[0][1:]
            translated = self.tokenizer.decode(
                self.tokenizer.convert_tokens_to_ids(target_tokens),
                skip_special_tokens=True
            )
            
            # 清理输出中的特殊标记
            translated = translated.replace("<unk>", "").strip()
            translated = " ".join(translated.split())  # 清理多余空格
            
            # 检测并处理异常重复
            if self._detect_repetition(translated):
                log_warning("检测到异常重复翻译，截断输出")
                translated = translated[:min(len(translated), 50)] + "..."
            
            return translated
        except Exception as e:
            log_warning(f"翻译失败: {e}")
            return text
        
    def _translate_loop(self):
        """翻译循环"""
        while self.running:
            try:
                # 从队列获取文本
                item = self.text_queue.get(timeout=0.5)
                text = item['text']
                is_chinese = item.get('is_chinese', False)
                
                # 如果已经是中文，不需要翻译，直接显示
                if is_chinese:
                    self.result_queue.put({
                        'original': text,
                        'translated': text,
                        'is_chinese': True
                    })
                    log_info("中文，无需翻译")
                    continue
                
                # 仅原文模式，跳过翻译（不需要等待模型加载）
                if self.skip_translation:
                    self.result_queue.put({
                        'original': text,
                        'translated': text,
                        'is_chinese': False
                    })
                    continue
                
                # 需要翻译时，先确保模型已加载
                if not self.model_loaded:
                    # 模型还没加载完成，暂时跳过（返回原文）
                    self.result_queue.put({
                        'original': text,
                        'translated': text,
                        'is_chinese': False
                    })
                    log_info("翻译模型未就绪，暂时返回原文")
                    continue
                
                # 非中文，需要翻译成中文
                try:
                    t0 = time.time()
                    translated = self._translate(text)
                    t1 = time.time()
                    
                    log_performance(f"[翻译] CTranslate2 耗时: {(t1-t0)*1000:.1f}ms")
                    
                    if translated:
                        self.result_queue.put({
                            'original': text,
                            'translated': translated,
                            'is_chinese': False
                        })
                        log_info(f"翻译: {translated}")
                    else:
                        # 翻译结果为空，显示原文
                        self.result_queue.put({
                            'original': text,
                            'translated': text,
                            'is_chinese': False
                        })
                except Exception as e:
                    log_warning(f"翻译错误: {e}")
                    # 即使翻译失败，也发送原文
                    self.result_queue.put({
                        'original': text,
                        'translated': f"[翻译失败] {text}",
                        'is_chinese': False
                    })
                    
            except queue.Empty:
                continue
            except Exception as e:
                if self.running:
                    log_warning(f"翻译模块错误: {e}")
    
    def start(self):
        """启动翻译服务"""
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._translate_loop, daemon=True)
            self.thread.start()
            log_info("翻译服务已启动")
    
    def stop(self):
        """停止翻译服务"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)
        log_info("翻译服务已停止")
    
    def is_running(self):
        """检查是否正在运行"""
        return self.running
