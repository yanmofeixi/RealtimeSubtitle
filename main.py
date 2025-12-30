"""
RealtimeSubtitle - 实时双语字幕系统
主程序入口（无GUI版本，仅托盘控制）
"""

import queue
import threading
import ctypes
import tkinter as tk

from audio_capture import AudioCapture
from speech_recognizer import SpeechRecognizer
from translator import Translator
from subtitle_window import SubtitleWindow
from system_tray import SystemTray
from logger import log_info, log_warning, log_error


# 设置应用程序 ID（Windows 任务栏图标）
myappid = 'realtime.subtitle.app.1.0'
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)


class RealtimeSubtitleApp:
    """实时字幕应用主类（无GUI版本）"""
    
    def __init__(self):
        """初始化应用"""
        # 创建队列
        self.audio_queue = queue.Queue()
        self.text_queue = queue.Queue()
        self.result_queue = queue.Queue()
        
        # 创建隐藏的主窗口（用于 tkinter 事件循环）
        self.root = tk.Tk()
        self.root.withdraw()  # 隐藏主窗口
        
        # 创建模块
        self.audio_capture = AudioCapture(self.audio_queue)
        self.speech_recognizer = SpeechRecognizer(self.audio_queue, self.text_queue)
        self.translator = Translator(self.text_queue, self.result_queue)
        self.subtitle_window = SubtitleWindow(self.root, on_close_callback=self._on_close)
        
        # 创建系统托盘
        self.system_tray = SystemTray(
            on_show_callback=self._show_subtitle,
            on_hide_callback=self._hide_subtitle,
            on_toggle_callback=self._toggle_recognition,
            on_exit_callback=self._on_close,
            on_mode_callback=self._toggle_mode,
            get_status_callback=self._get_status
        )
        
        # 状态
        self.running = False
        self.display_mode = 'original'  # 默认仅原文模式（Whisper加载完即可用）
        self.subtitle_visible = True
        self.whisper_loading = True   # Whisper 正在加载
        self.whisper_loaded = False   # Whisper 加载完成
        self.translator_loading = True  # 翻译模型正在加载
        self.translator_loaded = False  # 翻译模型加载完成
        
        # 设置翻译器默认跳过翻译（仅原文模式）
        self.translator.skip_translation = True
        
        # 绑定关闭事件
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        
        # 启动结果处理
        self._start_result_handler()
        
        # 启动系统托盘
        self.system_tray.start()
        
        # 显示字幕窗口
        self.subtitle_window.show()
        
        # 在字幕窗口显示加载状态（不自动清除）
        self.subtitle_window.update_subtitle("正在加载模型...", "请稍候，首次加载约需 30 秒", True, auto_clear=False)
        
        # 开始预加载模型
        self._preload_models()
    
    def _preload_models(self):
        """预加载所有模型（分步加载）"""
        log_info("开始预加载模型...")
        
        def load_whisper():
            # 加载 Whisper 模型
            whisper_success = self.speech_recognizer._load_model()
            self.root.after(0, lambda: self._on_whisper_loaded(whisper_success))
        
        def load_translator():
            # 加载翻译模型
            translator_success = self.translator._load_model()
            self.root.after(0, lambda: self._on_translator_loaded(translator_success))
        
        # 并行加载两个模型
        threading.Thread(target=load_whisper, daemon=True).start()
        threading.Thread(target=load_translator, daemon=True).start()
    
    def _on_whisper_loaded(self, success):
        """Whisper 模型加载完成回调"""
        self.whisper_loading = False
        self.whisper_loaded = success
        
        if success:
            log_info("Whisper 模型加载完成，自动开始识别（仅原文模式）")
            # 自动开始识别
            self._start_recognition()
            # 清空字幕，等待实际识别结果
            self.subtitle_window.update_subtitle("", "", False, auto_clear=False)
            self.system_tray.update_tooltip("实时双语字幕 - 运行中")
        else:
            log_error("Whisper 模型加载失败")
            self.subtitle_window.update_subtitle("语音识别加载失败!", "请检查日志文件", True, auto_clear=False)
            self.system_tray.update_tooltip("实时双语字幕 - 加载失败")
        
        # 更新托盘菜单
        self.system_tray._update_menu()
    
    def _on_translator_loaded(self, success):
        """翻译模型加载完成回调"""
        self.translator_loading = False
        self.translator_loaded = success
        
        if success:
            log_info("翻译模型加载完成，双语/仅译文模式可用")
            # 不显示状态文字，保持字幕窗口等待实际内容
        else:
            log_error("翻译模型加载失败")
            # 不覆盖字幕显示，因为 Whisper 可能还能用
        
        # 更新托盘菜单
        self.system_tray._update_menu()
    
    def _get_status(self):
        """获取当前状态"""
        return {
            'is_running': self.running,
            'is_subtitle_visible': self.subtitle_visible,
            'display_mode': self.display_mode,
            'whisper_loading': self.whisper_loading,
            'whisper_loaded': self.whisper_loaded,
            'translator_loading': self.translator_loading,
            'translator_loaded': self.translator_loaded
        }
    
    def _toggle_recognition(self):
        """切换识别状态"""
        # 只要 Whisper 加载完成就可以开始识别（仅原文模式）
        if self.whisper_loading or not self.whisper_loaded:
            return
            
        if self.running:
            self._stop_recognition()
        else:
            self._start_recognition()
    
    def _start_recognition(self):
        """开始识别"""
        self.running = True
        self.audio_capture.start()
        self.speech_recognizer.start()
        self.translator.start()
        log_info("识别已开始")
        
        # 自动显示字幕窗口
        if not self.subtitle_visible:
            self._show_subtitle()
        
        # 更新托盘提示
        self.system_tray.update_tooltip("实时双语字幕 - 运行中")
    
    def _stop_recognition(self):
        """停止识别"""
        self.running = False
        self.audio_capture.stop()
        self.speech_recognizer.stop()
        self.translator.stop()
        log_info("识别已停止")
        
        # 更新托盘提示
        self.system_tray.update_tooltip("实时双语字幕 - 已停止")
    
    def _toggle_mode(self, mode=None):
        """切换显示模式"""
        # 如果没有指定模式，使用旧的循环切换逻辑
        if mode is None:
            if not self.translator_loaded:
                return
            if self.display_mode == 'bilingual':
                mode = 'translated'
            elif self.display_mode == 'translated':
                mode = 'original'
            else:
                mode = 'bilingual'
        
        # 切换到需要翻译的模式时，检查翻译模型
        if mode in ('bilingual', 'translated') and not self.translator_loaded:
            return
        
        # 设置模式
        self.display_mode = mode
        if mode == 'original':
            self.translator.skip_translation = True
            mode_name = "仅原文"
        elif mode == 'translated':
            self.translator.skip_translation = False
            mode_name = "仅译文"
        else:
            self.translator.skip_translation = False
            mode_name = "双语"
        
        log_info(f"显示模式切换为: {mode_name}")
    
    def _show_subtitle(self):
        """显示字幕"""
        self.root.after(0, self._do_show_subtitle)
    
    def _do_show_subtitle(self):
        """实际显示字幕"""
        self.subtitle_window.show()
        self.subtitle_visible = True
    
    def _hide_subtitle(self):
        """隐藏字幕"""
        self.root.after(0, self._do_hide_subtitle)
    
    def _do_hide_subtitle(self):
        """实际隐藏字幕"""
        self.subtitle_window.hide()
        self.subtitle_visible = False
    
    def _start_result_handler(self):
        """启动结果处理"""
        def handler():
            try:
                while True:
                    try:
                        result = self.result_queue.get_nowait()
                        original = result['original']
                        translated = result['translated']
                        
                        # 根据显示模式决定如何显示
                        if self.display_mode == 'original':
                            # 仅原文
                            self.subtitle_window.update_subtitle(original, original, False)
                        elif self.display_mode == 'translated':
                            # 仅译文
                            self.subtitle_window.update_subtitle(original, translated, False)
                        else:
                            # 双语
                            self.subtitle_window.update_subtitle(original, translated, True)
                    except queue.Empty:
                        break
            except Exception as e:
                log_warning(f"结果处理错误: {e}")
            
            # 定时调用
            self.root.after(100, handler)
        
        self.root.after(100, handler)
    
    def _on_close(self):
        """关闭应用"""
        log_info("正在关闭应用...")
        self._stop_recognition()
        self.system_tray.stop()
        
        # 释放 GPU 模型资源
        try:
            log_info("释放 GPU 资源...")
            # 释放 Whisper 模型
            if hasattr(self.speech_recognizer, 'model') and self.speech_recognizer.model:
                del self.speech_recognizer.model
                self.speech_recognizer.model = None
            
            # 释放翻译模型
            if hasattr(self.translator, 'translator') and self.translator.translator:
                del self.translator.translator
                self.translator.translator = None
            if hasattr(self.translator, 'tokenizer') and self.translator.tokenizer:
                del self.translator.tokenizer
                self.translator.tokenizer = None
            
            # 清空 CUDA 缓存
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
                log_info("CUDA 缓存已清空")
        except Exception as e:
            log_warning(f"释放 GPU 资源时出错: {e}")
        
        # 确保字幕窗口被销毁
        try:
            self.subtitle_window.destroy()
        except:
            pass
        
        # 销毁主窗口并退出
        try:
            self.root.quit()
            self.root.destroy()
        except:
            pass
        
        # 强制退出进程
        log_info("程序退出")
        import os
        os._exit(0)
    
    def run(self):
        """运行应用"""
        log_info("实时双语字幕系统启动")
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            log_info("收到中断信号，正在退出...")
            self._on_close()


def main():
    """主函数"""
    try:
        app = RealtimeSubtitleApp()
        app.run()
    except Exception as e:
        log_error(f"程序异常: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
